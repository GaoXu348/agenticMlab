"""PDF 下载 + 文字/图像抽取 + 与 query 相关段落筛选。"""
import os
import re
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urljoin

import fitz  # PyMuPDF
import requests

from config import CFG


def _safe_filename(s: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]", "_", s or "paper")[:80]


_BROWSER_HEADERS = {
    # 真实 Chrome UA：很多学术出版站点（biorxiv、ieeexplore 等）会用
    # 简易反爬，明显是 bot 的 UA 直接 403。
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/121.0.0.0 Safari/537.36"
    ),
    "Accept": "application/pdf,application/octet-stream;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def _is_pdf_file(path: str) -> bool:
    try:
        with open(path, "rb") as f:
            return f.read(5).startswith(b"%PDF")
    except OSError:
        return False


# Google Scholar 规范的 PDF 直链 meta tag。Nature/PLOS/Wiley/Elsevier/Springer/
# PMC/IEEE 等几乎全部学术出版社都按此规范在 HTML 落地页加这个 meta。
_CITATION_PDF_PATTERNS = [
    re.compile(
        rb'<meta[^>]+name=["\']citation_pdf_url["\'][^>]+'
        rb'content=["\']([^"\']+)["\']',
        re.IGNORECASE,
    ),
    re.compile(  # 有的网站 content 在 name 前
        rb'<meta[^>]+content=["\']([^"\']+)["\'][^>]+'
        rb'name=["\']citation_pdf_url["\']',
        re.IGNORECASE,
    ),
]


def _extract_citation_pdf_url(path: str, base_url: str) -> Optional[str]:
    """从已落地的 HTML 文件里抠 citation_pdf_url meta；相对路径会用 base_url 拼绝对。"""
    try:
        with open(path, "rb") as f:
            head = f.read(256 * 1024)  # HTML 头部 256KB 够了
    except OSError:
        return None
    for pat in _CITATION_PDF_PATTERNS:
        m = pat.search(head)
        if m:
            target = m.group(1).decode("utf-8", errors="ignore").strip()
            if target:
                return urljoin(base_url, target)
    return None


def download_pdf(url: str, paper_id: str,
                 _meta_retries_left: int = 1) -> Optional[str]:
    """带缓存的下载。返回本地 PDF 路径，失败返回 None。

    若服务器返回的是 HTML 落地页(不是 PDF)，会尝试解析 citation_pdf_url meta
    并自动重试一次真实 PDF URL —— 这对 Nature / PLOS / Wiley / Elsevier /
    Springer / PMC 等学术出版社几乎都有效。
    """
    if not url:
        return None
    Path(CFG.cache_dir).mkdir(parents=True, exist_ok=True)
    fname = f"{_safe_filename(paper_id)}.pdf"
    path = os.path.join(CFG.cache_dir, fname)

    # 命中缓存且确认是真 PDF 时直接复用
    if os.path.exists(path) and os.path.getsize(path) > 1024 and _is_pdf_file(path):
        return path
    if os.path.exists(path):
        try:
            os.remove(path)
        except OSError:
            pass

    try:
        r = requests.get(
            url,
            timeout=CFG.download_timeout,
            stream=True,
            headers=_BROWSER_HEADERS,
            allow_redirects=True,
        )
        r.raise_for_status()
        final_url = r.url  # 跟随重定向后的真实 URL,用于解析相对路径
        with open(path, "wb") as f:
            for chunk in r.iter_content(8192):
                if chunk:
                    f.write(chunk)
    except Exception as e:
        print(f"[extractor] download failed for {paper_id}: {e}")
        if os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass
        return None

    if _is_pdf_file(path):
        return path

    # 不是 PDF —— 可能是 HTML 落地页,尝试抠 citation_pdf_url 再下
    if _meta_retries_left > 0:
        meta_url = _extract_citation_pdf_url(path, final_url)
        try:
            os.remove(path)
        except OSError:
            pass
        if meta_url and meta_url != url:
            print(f"[extractor] HTML landing page detected for {paper_id}; "
                  f"following citation_pdf_url → {meta_url}")
            return download_pdf(meta_url, paper_id,
                                _meta_retries_left=_meta_retries_left - 1)
        print(f"[extractor] response is not PDF and no citation_pdf_url meta "
              f"for {paper_id}: {url}")
        return None

    # meta 重试后仍非 PDF
    print(f"[extractor] response is not PDF (likely blocked) for {paper_id}: {url}")
    try:
        os.remove(path)
    except OSError:
        pass
    return None


def download_pdf_any(urls, paper_id: str) -> Optional[str]:
    """按顺序尝试多个候选 URL，返回首个成功保存的 PDF 路径。"""
    for url in (urls or []):
        if not url:
            continue
        path = download_pdf(url, paper_id)
        if path:
            return path
    return None


def select_relevant_snippet(text: str, query: str,
                            window: Optional[int] = None) -> str:
    """按段切分，关键词重叠打分，挑选最相关段落直到填满 window。"""
    window = window or CFG.max_chars_per_paper
    if not text:
        return ""
    if not query or len(text) <= window:
        return text[:window]

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text)
                  if len(p.strip()) > 40]
    q_tokens = [t.lower() for t in re.findall(r"\w+", query) if len(t) > 2]
    if not q_tokens or not paragraphs:
        return text[:window]

    def score(p: str) -> int:
        pl = p.lower()
        return sum(pl.count(t) for t in q_tokens)

    ranked = sorted(paragraphs, key=score, reverse=True)
    selected: List[str] = []
    total = 0
    for p in ranked:
        if score(p) == 0:
            break
        if total + len(p) > window:
            continue
        selected.append(p)
        total += len(p)
    return "\n\n".join(selected) if selected else text[:window]


def extract_pdf(pdf_path: str, query: str = "") -> Dict:
    """从本地 PDF 抽取文字与图像，返回 dict。"""
    doc = fitz.open(pdf_path)
    text_parts: List[str] = []
    images: List[Dict] = []

    img_dir = os.path.join(CFG.cache_dir, "images", Path(pdf_path).stem)
    if CFG.extract_images:
        Path(img_dir).mkdir(parents=True, exist_ok=True)

    img_count = 0
    try:
        for pno, page in enumerate(doc):
            text_parts.append(page.get_text("text") or "")
            if not CFG.extract_images or img_count >= CFG.max_images_per_paper:
                continue
            for ii, img in enumerate(page.get_images(full=True)):
                if img_count >= CFG.max_images_per_paper:
                    break
                xref = img[0]
                try:
                    pix = fitz.Pixmap(doc, xref)
                    if pix.width < 80 or pix.height < 80:
                        pix = None
                        continue
                    if pix.n - pix.alpha > 3:  # CMYK -> RGB
                        pix = fitz.Pixmap(fitz.csRGB, pix)
                    out_path = os.path.join(img_dir, f"p{pno}_{ii}.png")
                    pix.save(out_path)
                    images.append({
                        "page": pno, "path": out_path,
                        "w": pix.width, "h": pix.height,
                    })
                    img_count += 1
                    pix = None
                except Exception as e:
                    print(f"[extractor] img skip p{pno} #{ii}: {e}")
                    continue
    finally:
        doc.close()

    full_text = "\n".join(text_parts)
    snippet = select_relevant_snippet(full_text, query)
    return {
        "ok": True,
        "pdf_path": pdf_path,
        "full_text_len": len(full_text),
        "snippet": snippet,
        "images": images,
    }
