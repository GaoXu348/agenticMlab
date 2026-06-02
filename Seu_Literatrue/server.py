"""FastMCP 文献检索增强服务器。

运行模式由 MCP_TRANSPORT 环境变量决定:
    stdio (默认)  → 本机 Claude Desktop / Cursor / MCP Inspector 直连
    http          → Streamable-HTTP，监听 0.0.0.0:7860,带可选 Bearer 鉴权

本地运行:
    python server.py                          # stdio
    MCP_TRANSPORT=http python server.py       # HTTP

HF Spaces / Docker:  Dockerfile 已设 MCP_TRANSPORT=http 默认值
"""
import os
from typing import List, Dict, Optional

from fastmcp import FastMCP

from config import CFG
from llm_client import chat_safe
from searcher import (
    dispatch_search,
    search_arxiv,
    search_semantic_scholar,
    search_openalex,
    fetch_by_doi,
    extra_pdf_urls_from_doi,
    unpaywall_pdf_urls,
    _clean_doi,
)
from extractor import download_pdf, download_pdf_any, extract_pdf

_SOURCE_FUNCS = {
    "openalex": search_openalex,
    "semantic_scholar": search_semantic_scholar,
    "arxiv": search_arxiv,
}


def _has_cjk(s: str) -> bool:
    return any("一" <= ch <= "鿿" for ch in s or "")

mcp = FastMCP("literature-retrieval")

# ------------------------------------------------------------------
# 业务函数 (普通函数，便于复用与单测)
# ------------------------------------------------------------------

TOPIC_PROMPT = """你是文献检索助手。请把用户问题转换为 1-3 个英文检索 topic，每行一个。
要求：
- 仅输出 topic，不要解释、不要编号
- 每个 topic 控制在 3-8 个英文单词、短语形式
- 覆盖问题的核心概念与相邻方向，便于在 arXiv / Semantic Scholar 检索
用户问题: {query}
Topics:"""


def _parse_topics(query: str) -> List[str]:
    out = chat_safe(
        [{"role": "user", "content": TOPIC_PROMPT.format(query=query)}],
        fallback="",
        temperature=0.2,
        max_tokens=200,
    )
    topics = [ln.strip("-•* ").strip() for ln in out.splitlines() if ln.strip()]
    topics = [t for t in topics if 3 <= len(t) <= 120][:3]
    if topics:
        return topics
    # LLM 不可用时的兜底：中文 query 不适合直接喂给 arXiv，给出明确提示
    if _has_cjk(query):
        print("[server] WARN: LLM unavailable and query is CJK; "
              "arXiv search will likely return nothing or 429. "
              "Please fix LLM (check LLM_BASE_URL / API key / openai+httpx versions).")
    return [query]


def _rerank_by_query(papers: List[Dict], query: str,
                     prefer_pdf: bool = True) -> List[Dict]:
    q_terms = [w.lower() for w in query.split() if len(w) > 2]

    def score(p: Dict) -> tuple:
        text = (p.get("title", "") + " " + p.get("abstract", "")).lower()
        kw = sum(text.count(t) for t in q_terms) if q_terms else 0
        has_pdf = 1 if (prefer_pdf and p.get("pdf_url")) else 0
        return (has_pdf, kw)  # 先有 pdf，再关键词

    return sorted(papers, key=score, reverse=True)


_RELEVANCE_PROMPT = """你是文献筛选助手。下面是用户问题，以及检索到的若干候选文献的标题与摘要（带编号）。
请判断哪些文献与用户问题**真正相关**（主题对齐，不只是表面词汇相似）。

用户问题: {query}

候选文献:
{papers}

只返回相关文献的编号，用英文逗号分隔（例如: 0,2,5）。若一篇都不相关，返回 NONE。不要解释。
Answer:"""


def _filter_by_relevance(papers: List[Dict], query: str) -> List[Dict]:
    """用一次 LLM 调用做语义级筛选，剔除表面词汇相似但主题无关的论文。"""
    if not papers:
        return papers
    import re
    lines = []
    for i, p in enumerate(papers):
        title = (p.get("title") or "")[:140]
        abs_ = (p.get("abstract") or "")[:320].replace("\n", " ")
        lines.append(f"[{i}] {title}\n    {abs_}")
    out = chat_safe(
        [{"role": "user",
          "content": _RELEVANCE_PROMPT.format(query=query, papers="\n\n".join(lines))}],
        fallback="",
        temperature=0,
        max_tokens=80,
    )
    if not out:
        print("[server] relevance filter skipped (LLM unavailable)")
        return papers
    # LLM 说 NONE 就相信它：全部不相关，返回空（让上层知道这一轮检索失败）
    if "NONE" in out.upper() and not re.search(r"\d", out):
        print("[server] relevance filter: LLM judged ALL irrelevant; dropping all")
        return []
    keep = {int(x) for x in re.findall(r"\d+", out) if 0 <= int(x) < len(papers)}
    if not keep:
        print("[server] relevance filter: no valid indices parsed; keeping originals")
        return papers
    kept = [p for i, p in enumerate(papers) if i in keep]
    print(f"[server] relevance filter: {len(papers)} -> {len(kept)}")
    return kept


def _search_topic_with_fallback(topic: str, k: int,
                                venue_filter: Optional[str] = None) -> List[Dict]:
    """按 CFG.search_chain 顺序逐源尝试，首个返回非空即停。

    venue_filter 仅对 OpenAlex 有效。若指定，强制走 OpenAlex（其它源不支持
    journal/preprint 过滤，否则会输出与请求不一致的结果）。
    """
    if venue_filter:
        try:
            return search_openalex(topic, max_results=k,
                                   venue_filter=venue_filter)
        except Exception as e:
            print(f"[server] openalex (venue_filter={venue_filter}) "
                  f"failed for {topic!r}: {e}")
            return []

    chain = [s.strip() for s in CFG.search_chain.split(",") if s.strip()]
    for source in chain:
        fn = _SOURCE_FUNCS.get(source)
        if fn is None:
            print(f"[server] unknown source in chain: {source}")
            continue
        try:
            res = fn(topic, max_results=k)
        except Exception as e:
            print(f"[server] {source} failed for {topic!r}: {e}")
            res = []
        if res:
            return res
        print(f"[server] {source} empty for topic={topic!r}, trying next")
    print(f"[server] all sources exhausted for topic={topic!r}")
    return []


# ------------------------------------------------------------------
# MCP tools
# ------------------------------------------------------------------

@mcp.tool
def parse_query_to_topics(query: str) -> List[str]:
    """把用户 query 解析为 1-3 个英文检索 topic（短语形式）。"""
    return _parse_topics(query)


@mcp.tool
def search_literature(topic: str,
                      top_k: Optional[int] = None,
                      source: str = "openalex",
                      venue_filter: Optional[str] = None) -> List[Dict]:
    """根据 topic 检索文献，返回 top_k 条元数据。

    source:       "openalex"(默认) | "arxiv" | "semantic_scholar"
    venue_filter: 仅 openalex 支持; "journal" / "preprint" / "conference" / 原生 filter
    """
    k = top_k or CFG.search_top_k
    if source == "openalex":
        return search_openalex(topic, max_results=k * 2,
                               venue_filter=venue_filter)[:k]
    return dispatch_search(topic, source=source, max_results=k * 2)[:k]


@mcp.tool
def extract_paper_content(pdf_url: str,
                          paper_id: str,
                          query: str = "") -> Dict:
    """下载并抽取单篇 PDF：返回相关文字片段 + 图像路径列表。"""
    path = download_pdf(pdf_url, paper_id)
    if not path:
        return {"ok": False, "error": "download_failed", "pdf_url": pdf_url}
    try:
        return extract_pdf(path, query=query)
    except Exception as e:
        return {"ok": False, "error": f"extract_failed: {e}", "pdf_path": path}


@mcp.tool
def retrieve_and_extract(query: str,
                         top_k: Optional[int] = None,
                         download: bool = True,
                         topics: Optional[List[str]] = None,
                         venue_filter: Optional[str] = None) -> Dict:
    """端到端：query → topics → 多源检索合并去重 → LLM 过滤 → rerank → (可选)下载抽取。

    参数:
      query:        原始用户问题（可中文）
      top_k:        返回篇数，默认 CFG.search_top_k=10
      download:     是否下载 PDF 并抽取
      topics:       可选英文 topic 列表。显式传入则跳过 LLM 解析
      venue_filter: 可选 venue 过滤，强制走 OpenAlex
                    "journal"    → Nature/Science/Cell/IEEE 等期刊
                    "preprint"   → arXiv/bioRxiv 等预印本
                    "conference" → 会议论文
                    None / "any" → 不过滤(默认)

    返回:
        {
          "query": ..., "topics": [...],
          "papers": [ {..元数据(含 doi).., "extract": {...}} ],
          "status": "ok" | "llm_unavailable_no_english_topics"
        }
    """
    k = top_k or CFG.search_top_k

    if not topics:
        topics = _parse_topics(query)

    if (len(topics) == 1 and topics[0] == query and _has_cjk(query)):
        msg = ("LLM unavailable and query is CJK; aborting search. "
               "Pass `topics=['english phrase', ...]` to bypass LLM.")
        print(f"[server] {msg}")
        return {"query": query, "topics": topics, "papers": [],
                "status": "llm_unavailable_no_english_topics"}

    # 每个 topic 多取一些候选(2*k)，让 LLM 过滤有更大池子可选
    per_topic_k = max(k * 2, 10)
    merged: List[Dict] = []
    seen = set()
    for t in topics:
        for p in _search_topic_with_fallback(t, per_topic_k,
                                              venue_filter=venue_filter):
            pid = p.get("id")
            if pid and pid not in seen:
                seen.add(pid)
                merged.append(p)

    merged = _filter_by_relevance(merged, query)
    merged = _rerank_by_query(merged, query, prefer_pdf=download)[:k]

    if download:
        for p in merged:
            _attach_extract(p, query=query, download=True)

    return {"query": query, "topics": topics, "papers": merged, "status": "ok"}


# ------------------------------------------------------------------
# DOI-based tools
# ------------------------------------------------------------------

def _attach_extract(paper: Dict, query: str, download: bool) -> Dict:
    """复用：给一篇 paper 下载 PDF 并抽取内容，结果挂到 paper['extract']。

    URL 尝试顺序:
      1) paper.pdf_url
      2) paper.alt_pdf_urls (OpenAlex 多 location)
      3) extra_pdf_urls_from_doi (biorxiv v1~v5, arxiv 拼接)
      4) Unpaywall 镜像 (只在上面全失败时调用，省 API)
    """
    if not download:
        return paper

    primary: List[str] = []
    if paper.get("pdf_url"):
        primary.append(paper["pdf_url"])
    for u in (paper.get("alt_pdf_urls") or []):
        if u and u not in primary:
            primary.append(u)
    for u in extra_pdf_urls_from_doi(paper.get("doi", "")):
        if u and u not in primary:
            primary.append(u)

    pid = paper.get("id") or paper.get("doi") or "paper"
    all_tried: List[str] = list(primary)
    path = download_pdf_any(primary, pid) if primary else None

    # 主 URL 全失败 → Unpaywall 兜底找其他合法 OA 镜像
    if not path:
        unpaywall = [
            u for u in unpaywall_pdf_urls(paper.get("doi", ""))
            if u not in primary
        ]
        if unpaywall:
            print(f"[server] primary URLs failed; trying {len(unpaywall)} "
                  f"Unpaywall mirror(s) for doi={paper.get('doi')}")
            all_tried.extend(unpaywall)
            path = download_pdf_any(unpaywall, pid)

    if not path:
        paper["extract"] = {
            "ok": False,
            "error": "no_pdf_url" if not all_tried else "all_pdf_urls_failed",
            "tried_urls": all_tried,
        }
        return paper

    try:
        paper["extract"] = extract_pdf(path, query=query)
    except Exception as e:
        paper["extract"] = {"ok": False, "error": f"extract_failed: {e}"}
    return paper


@mcp.tool
def fetch_paper_by_doi(doi: str, query: str = "",
                       download: bool = True) -> Dict:
    """按 DOI 拉取单篇论文元数据；download=True 时同时下载 PDF 并抽取相关片段。

    返回: {"ok": bool, "paper": {...元数据..., "extract": {...}}, ...}
    """
    clean = _clean_doi(doi)
    if not clean:
        return {"ok": False, "error": "invalid_doi", "doi": doi}
    paper = fetch_by_doi(clean)
    if not paper:
        return {"ok": False, "error": "doi_not_found", "doi": clean}
    _attach_extract(paper, query=query, download=download)
    return {"ok": True, "paper": paper}


@mcp.tool
def fetch_papers_by_dois(dois: List[str], query: str = "",
                         download: bool = True) -> Dict:
    """批量按 DOI 拉取论文；返回与 retrieve_and_extract 一致的结构。"""
    papers: List[Dict] = []
    for d in dois or []:
        clean = _clean_doi(d) if d else ""
        if not clean:
            papers.append({"doi": d, "ok": False, "error": "invalid_doi"})
            continue
        p = fetch_by_doi(clean)
        if not p:
            papers.append({"doi": clean, "ok": False, "error": "doi_not_found"})
            continue
        _attach_extract(p, query=query, download=download)
        papers.append(p)
    return {"query": query, "dois": dois, "papers": papers}


# ------------------------------------------------------------------
# Transport / 鉴权
# ------------------------------------------------------------------

def _get_http_app():
    """跨 FastMCP 版本拿到底层 Starlette app。

    重要: 用 stateless_http=True + json_response=True。
    HF Spaces 反向代理会剥掉自定义响应头(包括 mcp-session-id), 导致
    客户端拿不到 session 后续请求被拒("Bad Request: Missing session ID")。
    stateless 模式下每个请求独立, 不依赖 session, 反向代理友好。
    json_response 也绕开 SSE 流响应, 更稳。
    """
    import inspect
    for method_name in ("http_app", "streamable_http_app"):
        method = getattr(mcp, method_name, None)
        if not callable(method):
            continue
        params = inspect.signature(method).parameters
        kwargs = {}
        if "stateless_http" in params:
            kwargs["stateless_http"] = True
        if "json_response" in params:
            kwargs["json_response"] = True
        try:
            return method(**kwargs)
        except TypeError:
            return method()
    raise RuntimeError(
        "Current FastMCP version doesn't expose an HTTP app builder; "
        "upgrade to fastmcp>=2.6"
    )


def _build_app_with_auth(auth_token: str):
    """给 MCP Starlette app 套一层 Bearer 鉴权 + 健康检查（纯 ASGI 实现）。

    关键: 不用 BaseHTTPMiddleware —— 它会缓冲请求/响应体, 破坏
    MCP streamable-http 的 SSE 流式协议, 触发 "Missing session ID" 错误。
    这里用 raw ASGI middleware, 不读 body、不读 response, 真正透传。
    """
    from starlette.responses import JSONResponse

    base_app = _get_http_app()
    health_paths = {"/", "/health"}

    async def app(scope, receive, send):
        if scope["type"] != "http":
            return await base_app(scope, receive, send)

        path = scope.get("path", "")

        # 关键: FastMCP 把路由挂在 /mcp (无斜杠),客户端 / 反向代理常带 /mcp/。
        # Starlette 默认会发 307 跳转把 /mcp/ -> /mcp,但 HF Spaces 反向代理在
        # 转发 307 时把 POST 改成了 GET,协议直接崩。
        # 这里在 ASGI 层把 /mcp/ 直接重写成 /mcp,不发跳转,不改方法,完全透明。
        if path == "/mcp/":
            scope = dict(scope)
            scope["path"] = "/mcp"
            scope["raw_path"] = b"/mcp"
            path = "/mcp"

        # 健康检查路径不走鉴权,直接返回 JSON
        if path in health_paths:
            response = JSONResponse({
                "status": "ok",
                "service": "literature-mcp",
                "mcp_endpoint": "/mcp",
            })
            return await response(scope, receive, send)

        # 鉴权(仅当配置了 token)
        if auth_token:
            auth_header = ""
            for k, v in scope.get("headers", []):
                if k.lower() == b"authorization":
                    auth_header = v.decode("latin-1")
                    break
            if auth_header != f"Bearer {auth_token}":
                response = JSONResponse(
                    {"error": "unauthorized",
                     "hint": "send Authorization: Bearer <MCP_AUTH_TOKEN>"},
                    status_code=401,
                )
                return await response(scope, receive, send)

        # 透传给 MCP app, 不动 request/response 流
        return await base_app(scope, receive, send)

    return app


def _run_http():
    import uvicorn

    host = os.getenv("MCP_HOST", "0.0.0.0")
    port = int(os.getenv("MCP_PORT", "7860"))
    auth_token = (os.getenv("MCP_AUTH_TOKEN") or "").strip()

    if not auth_token:
        print("=" * 72)
        print("[server] WARNING: MCP_AUTH_TOKEN is NOT set.")
        print("[server] The MCP endpoint is PUBLIC — anyone who finds the URL")
        print("[server] can call your tools and burn through your LLM quota.")
        print("[server] Set MCP_AUTH_TOKEN as a HF Spaces secret to fix.")
        print("=" * 72)

    app = _build_app_with_auth(auth_token)
    print(f"[server] HTTP transport on {host}:{port}  "
          f"(auth={'ON' if auth_token else 'OFF'})")
    uvicorn.run(app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    transport = (os.getenv("MCP_TRANSPORT") or "stdio").lower()
    if transport in ("http", "streamable-http", "sse"):
        _run_http()
    else:
        mcp.run()  # stdio
