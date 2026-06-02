"""文献检索：arXiv 为主，Semantic Scholar 为备。返回统一 schema 的元数据。"""
import time
from typing import List, Dict, Optional
import arxiv
import requests

from config import CFG


_LAST_ARXIV_CALL = 0.0
_ARXIV_MIN_INTERVAL = 5.0  # arXiv 推荐 >=3s/req；偏保守减少 429

_LAST_S2_CALL = 0.0
_S2_MIN_INTERVAL = 1.1  # S2 未授权严格 1 rps，给一点冗余


def _throttle(last_attr_name: str, min_interval: float) -> None:
    g = globals()
    last = g.get(last_attr_name, 0.0)
    wait = min_interval - (time.time() - last)
    if wait > 0:
        time.sleep(wait)
    g[last_attr_name] = time.time()


def _arxiv_throttle() -> None:
    _throttle("_LAST_ARXIV_CALL", _ARXIV_MIN_INTERVAL)


def _s2_throttle() -> None:
    _throttle("_LAST_S2_CALL", _S2_MIN_INTERVAL)


def _clean_doi(doi) -> str:
    """统一 DOI 形式：去掉 URL 前缀 / "doi:" 前缀，返回裸 DOI（小写）。"""
    if not doi:
        return ""
    s = str(doi).strip()
    for prefix in (
        "https://doi.org/", "http://doi.org/",
        "https://dx.doi.org/", "http://dx.doi.org/",
        "doi:", "DOI:",
    ):
        if s.lower().startswith(prefix.lower()):
            s = s[len(prefix):]
            break
    return s


def search_arxiv(query: str, max_results: Optional[int] = None) -> List[Dict]:
    max_results = max_results or CFG.arxiv_max_results
    _arxiv_throttle()
    search = arxiv.Search(
        query=query,
        max_results=max_results,
        sort_by=arxiv.SortCriterion.Relevance,
    )
    client = arxiv.Client(page_size=max_results, delay_seconds=5, num_retries=5)
    out: List[Dict] = []
    try:
        for r in client.results(search):
            out.append({
                "source": "arxiv",
                "id": r.entry_id.split("/")[-1],
                "doi": _clean_doi(getattr(r, "doi", None)),
                "title": (r.title or "").strip(),
                "abstract": (r.summary or "").strip(),
                "authors": [a.name for a in r.authors],
                "published": r.published.isoformat() if r.published else None,
                "pdf_url": r.pdf_url,
                "url": r.entry_id,
            })
    except Exception as e:
        # 429 / 网络问题 → 不抛出，返回空，让上层尝试 fallback 源
        print(f"[searcher] arxiv search failed for {query!r}: {e}")
    return out


def search_semantic_scholar(query: str,
                            max_results: Optional[int] = None) -> List[Dict]:
    max_results = max_results or CFG.arxiv_max_results
    _s2_throttle()
    url = "https://api.semanticscholar.org/graph/v1/paper/search"
    params = {
        "query": query,
        "limit": max_results,
        "fields": "title,abstract,authors,year,openAccessPdf,externalIds,url",
    }
    headers = {"User-Agent": "Mozilla/5.0 LiteratureMCP/0.1"}
    if CFG.s2_api_key:
        headers["x-api-key"] = CFG.s2_api_key
    try:
        r = requests.get(url, params=params, timeout=30, headers=headers)
        r.raise_for_status()
        data = r.json().get("data", []) or []
    except Exception as e:
        print(f"[searcher] semantic_scholar fail: {e}")
        return []
    out: List[Dict] = []
    for p in data:
        pdf = (p.get("openAccessPdf") or {}).get("url")
        ext = p.get("externalIds") or {}
        arxiv_id = ext.get("ArXiv")
        doi = _clean_doi(ext.get("DOI"))
        # S2 没给 pdf 直链时，若有 arXiv ID 就拼出来兜底
        if not pdf and arxiv_id:
            pdf = f"https://arxiv.org/pdf/{arxiv_id}.pdf"
        pid = p.get("paperId") or arxiv_id or ""
        out.append({
            "source": "semantic_scholar",
            "id": pid,
            "doi": doi,
            "title": p.get("title") or "",
            "abstract": p.get("abstract") or "",
            "authors": [a["name"] for a in (p.get("authors") or [])],
            "published": str(p.get("year") or ""),
            "pdf_url": pdf,
            "url": p.get("url"),
        })
    return out


def _openalex_pdf_candidates(p: Dict) -> List[str]:
    """从一条 OpenAlex work 抽取去重后的 PDF URL 候选列表。"""
    oa = p.get("open_access") or {}
    primary_loc = p.get("primary_location") or {}
    best_oa_loc = p.get("best_oa_location") or {}
    locations = p.get("locations") or []
    pool = [
        oa.get("oa_url"),
        best_oa_loc.get("pdf_url"),
        primary_loc.get("pdf_url"),
    ] + [loc.get("pdf_url") for loc in locations if loc]
    seen: List[str] = []
    for u in pool:
        if u and u not in seen:
            seen.append(u)
    return seen


def _reconstruct_abstract(inv_idx: Optional[Dict]) -> str:
    """OpenAlex 返回的 abstract 是 inverted-index 格式，需要还原成自然语序。"""
    if not inv_idx:
        return ""
    pairs = []
    for word, positions in inv_idx.items():
        for pos in positions:
            pairs.append((pos, word))
    pairs.sort()
    return " ".join(w for _, w in pairs)


def search_openalex(query: str,
                    max_results: Optional[int] = None,
                    venue_filter: Optional[str] = None) -> List[Dict]:
    """OpenAlex /works: 免费、稳、相关性好，作为默认主源。

    venue_filter:
        None / "any" → 不过滤(默认)
        "journal"    → 只要期刊文章(Nature / Science / Cell / IEEE 等)
        "preprint"   → 只要预印本仓储(arXiv / bioRxiv 等)
        "conference" → 只要会议文章
        其它字符串    → 直接当作 OpenAlex 原生 filter 表达式
                       例: "primary_location.source.issn_l:1476-4687" (Nature)
    """
    max_results = max_results or CFG.arxiv_max_results
    url = "https://api.openalex.org/works"
    params = {
        "search": query,
        "per_page": min(max_results, 25),
        "select": ("id,doi,title,abstract_inverted_index,authorships,"
                   "publication_year,primary_location,best_oa_location,"
                   "locations,open_access"),
    }
    if CFG.contact_email:
        params["mailto"] = CFG.contact_email
    if venue_filter and venue_filter != "any":
        preset = {
            "journal":    "primary_location.source.type:journal",
            "preprint":   "primary_location.source.type:repository",
            "conference": "primary_location.source.type:conference",
        }
        params["filter"] = preset.get(venue_filter, venue_filter)
    ua = "LiteratureMCP/0.1"
    if CFG.contact_email:
        ua += f" (mailto:{CFG.contact_email})"
    try:
        r = requests.get(url, params=params, timeout=30,
                         headers={"User-Agent": ua})
        r.raise_for_status()
        data = r.json().get("results", []) or []
    except Exception as e:
        print(f"[searcher] openalex fail: {e}")
        return []
    out: List[Dict] = []
    for p in data:
        abstract = _reconstruct_abstract(p.get("abstract_inverted_index"))
        candidates = _openalex_pdf_candidates(p)
        oa_id = (p.get("id") or "").rstrip("/").split("/")[-1]
        doi = _clean_doi(p.get("doi"))
        out.append({
            "source": "openalex",
            "id": oa_id or doi,
            "doi": doi,
            "title": p.get("title") or "",
            "abstract": abstract,
            "authors": [
                a["author"]["display_name"]
                for a in (p.get("authorships") or []) if a.get("author")
            ],
            "published": str(p.get("publication_year") or ""),
            "pdf_url": candidates[0] if candidates else None,
            "alt_pdf_urls": candidates[1:],
            "url": p.get("id"),
        })
    return out


def fetch_by_doi(doi: str) -> Optional[Dict]:
    """按 DOI 解析单篇论文。走 OpenAlex /works/doi:<doi>，免 key、含 PDF 直链。"""
    clean = _clean_doi(doi)
    if not clean:
        return None
    url = f"https://api.openalex.org/works/doi:{clean}"
    params = {
        "select": ("id,doi,title,abstract_inverted_index,authorships,"
                   "publication_year,primary_location,best_oa_location,"
                   "locations,open_access"),
    }
    if CFG.contact_email:
        params["mailto"] = CFG.contact_email
    ua = "LiteratureMCP/0.1"
    if CFG.contact_email:
        ua += f" (mailto:{CFG.contact_email})"
    try:
        r = requests.get(url, params=params, timeout=30,
                         headers={"User-Agent": ua})
        r.raise_for_status()
        p = r.json()
    except Exception as e:
        print(f"[searcher] openalex DOI fetch fail for {clean!r}: {e}")
        return None
    abstract = _reconstruct_abstract(p.get("abstract_inverted_index"))
    candidates = _openalex_pdf_candidates(p)
    oa_id = (p.get("id") or "").rstrip("/").split("/")[-1]
    return {
        "source": "openalex",
        "id": oa_id or clean,
        "doi": _clean_doi(p.get("doi")) or clean,
        "title": p.get("title") or "",
        "abstract": abstract,
        "authors": [
            a["author"]["display_name"]
            for a in (p.get("authorships") or []) if a.get("author")
        ],
        "published": str(p.get("publication_year") or ""),
        "pdf_url": candidates[0] if candidates else None,
        "alt_pdf_urls": candidates[1:],
        "url": p.get("id"),
    }


def unpaywall_pdf_urls(doi: str, email: Optional[str] = None) -> List[str]:
    """通过 Unpaywall 拿 DOI 的所有 OA PDF 镜像（含出版社 / 仓储 / 预印本）。

    免费,但官方要求传一个真实邮箱(用 CONTACT_EMAIL env)。
    没设邮箱则直接返回 []，不会偷偷调用。
    """
    if not doi:
        return []
    email = email or CFG.contact_email
    if not email:
        return []
    clean = _clean_doi(doi)
    if not clean:
        return []
    url = f"https://api.unpaywall.org/v2/{clean}"
    try:
        r = requests.get(
            url,
            params={"email": email},
            timeout=20,
            headers={"User-Agent": f"LiteratureMCP/0.1 (mailto:{email})"},
        )
        if r.status_code == 404:
            return []  # Unpaywall 不认识这个 DOI
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        print(f"[searcher] unpaywall fail for {clean!r}: {e}")
        return []
    out: List[str] = []
    best = data.get("best_oa_location") or {}
    u = best.get("url_for_pdf") or best.get("url")
    if u:
        out.append(u)
    for loc in (data.get("oa_locations") or []):
        u = loc.get("url_for_pdf") or loc.get("url")
        if u and u not in out:
            out.append(u)
    return out


def extra_pdf_urls_from_doi(doi: str) -> List[str]:
    """按 DOI 前缀生成已知出版社的备用 PDF URL（OpenAlex 不一定记录全）。

    - 10.1101/*    → bioRxiv / medRxiv，尝试 v1~v5
    - 10.48550/arXiv.X → arXiv 直链
    """
    if not doi:
        return []
    d = doi.strip()
    dl = d.lower()
    out: List[str] = []
    if dl.startswith("10.1101/"):
        for v in (1, 2, 3, 4, 5):
            out.append(f"https://www.biorxiv.org/content/{d}v{v}.full.pdf")
            out.append(f"https://www.medrxiv.org/content/{d}v{v}.full.pdf")
    elif dl.startswith("10.48550/arxiv."):
        suffix = d.split("arxiv.", 1)[1] if "arxiv." in dl else ""
        if suffix:
            out.append(f"https://arxiv.org/pdf/{suffix}.pdf")
    return out


def dispatch_search(query: str, source: str = "openalex",
                    max_results: Optional[int] = None) -> List[Dict]:
    if source == "semantic_scholar":
        return search_semantic_scholar(query, max_results)
    if source == "arxiv":
        return search_arxiv(query, max_results)
    return search_openalex(query, max_results)
