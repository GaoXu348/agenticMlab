"""本地 in-memory 测试：不起子进程，直接调用 FastMCP server 中暴露的工具。

运行: python client_test.py

需要先把本地 LLM 服务（Ollama/vLLM/...）跑起来；或把 LLM_BASE_URL/MODEL/API_KEY
指向远端 OpenAI-Compatible 服务（DeepSeek 等）。
"""
import asyncio
import json

from fastmcp import Client

from server import mcp  # 直接复用 server 中的 FastMCP 实例


def _short(d, n=200):
    s = d if isinstance(d, str) else json.dumps(d, ensure_ascii=False)
    return s if len(s) <= n else s[:n] + "..."


async def main():
    async with Client(mcp) as client:
        # 1) 列出工具
        tools = await client.list_tools()
        print("== tools ==")
        for t in tools:
            print(f"  - {t.name}: {t.description or ''}")

        # 2) query -> topics
        print("\n== parse_query_to_topics ==")
        q = "如何用扩散模型做分子生成？关注图神经网络相关方法"
        r = await client.call_tool("parse_query_to_topics", {"query": q})
        topics = r.data
        print("topics:", topics)

        # 3) 单 topic 检索
        print("\n== search_literature ==")
        r = await client.call_tool(
            "search_literature",
            {"topic": topics[0] if topics else q, "top_k": 3, "source": "arxiv"},
        )
        for i, p in enumerate(r.data):
            print(f"  [{i}] {p['title'][:80]}  ({p['id']})")

        # 4) 端到端(download=False，先看广度)
        print("\n== retrieve_and_extract (top_k=10, no download) ==")
        r = await client.call_tool(
            "retrieve_and_extract",
            {"query": q, "top_k": 10, "download": False},
        )
        result = r.data
        print(f"  topics: {result['topics']}")
        for i, p in enumerate(result["papers"]):
            doi = p.get("doi") or "-"
            print(f"  [{i+1:>2}] {p['title'][:80]}")
            print(f"       doi={doi}  source={p.get('source')}  year={p.get('published')}")

        # 4b) journal-only (Nature/Science/Cell 等正式期刊)
        print("\n== retrieve_and_extract (venue_filter='journal', top_k=10) ==")
        r = await client.call_tool(
            "retrieve_and_extract",
            {"query": q, "top_k": 10, "download": False, "venue_filter": "journal"},
        )
        result = r.data
        for i, p in enumerate(result["papers"]):
            doi = p.get("doi") or "-"
            print(f"  [{i+1:>2}] {p['title'][:80]}")
            print(f"       doi={doi}  year={p.get('published')}")

        # 4c) 同 query 下载抽取 top_k=5 篇(快速验证)
        print("\n== retrieve_and_extract (top_k=5, download=True) ==")
        r = await client.call_tool(
            "retrieve_and_extract",
            {"query": q, "top_k": 5, "download": True},
        )
        result = r.data
        for p in result["papers"]:
            ext = p.get("extract") or {}
            print(f"  - {p['title'][:80]}")
            print(f"    doi={p.get('doi')!r}  ok={ext.get('ok')}  "
                  f"len={ext.get('full_text_len')}  images={len(ext.get('images') or [])}")

        # 4d) escape hatch: 手工传 topics 跳过 LLM（DeepSeek 挂时也能跑通）
        print("\n== retrieve_and_extract (manual topics, LLM-free path) ==")
        r = await client.call_tool(
            "retrieve_and_extract",
            {
                "query": q,
                "topics": [
                    "diffusion model molecular generation",
                    "equivariant graph neural network molecule design",
                ],
                "top_k": 5,
                "download": True,
            },
        )
        result = r.data
        for p in result["papers"]:
            ext = p.get("extract") or {}
            print(f"  - {p['title'][:80]}")
            print(f"    doi={p.get('doi')!r}  "
                  f"ok={ext.get('ok')}  "
                  f"snippet_len={len(ext.get('snippet') or '')}  "
                  f"images={len(ext.get('images') or [])}")

        # 5) 单 DOI 抽取
        print("\n== fetch_paper_by_doi ==")
        r = await client.call_tool(
            "fetch_paper_by_doi",
            {"doi": "10.1038/s42004-024-01233-z",
             "query": q, "download": True},
        )
        d = r.data
        if d.get("ok"):
            p = d["paper"]
            print(f"  title: {p['title']}")
            print(f"  doi:   {p['doi']}")
            print(f"  pdf:   {p.get('pdf_url')}")
            ext = p.get("extract") or {}
            print(f"  extract_ok={ext.get('ok')}  "
                  f"full_text_len={ext.get('full_text_len')}  "
                  f"images={len(ext.get('images') or [])}")
            print(f"  snippet: {_short(ext.get('snippet', ''), 220)}")
        else:
            print(f"  failed: {d}")

        # 6) 批量 DOI（混合：合法 + 非法 + arXiv 系 DOI）
        print("\n== fetch_papers_by_dois ==")
        dois = [
            "10.1038/s42004-024-01233-z",      # OpenAlex 已知
            "https://doi.org/10.48550/arXiv.2203.02923",  # 带前缀，会被清洗
            "10.9999/this-does-not-exist",     # 故意失败
        ]
        r = await client.call_tool(
            "fetch_papers_by_dois",
            {"dois": dois, "query": q, "download": True},
        )
        for p in r.data["papers"]:
            if p.get("ok") is False:
                print(f"  [FAIL] {p.get('doi')}  reason={p.get('error')}")
            else:
                ext = p.get("extract") or {}
                print(f"  [OK]   {p.get('doi')}  "
                      f"title={p['title'][:60]!r}  "
                      f"snippet_len={len(ext.get('snippet') or '')}")


if __name__ == "__main__":
    asyncio.run(main())
