"""统一 LLM 客户端：通过 OpenAI SDK 调用任意 OpenAI-Compatible 服务。"""
import time
from typing import List, Dict, Optional
from openai import OpenAI

from config import CFG

_client: Optional[OpenAI] = None

_TRANSIENT_CODES = {408, 425, 429, 500, 502, 503, 504}


def get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(base_url=CFG.llm_base_url, api_key=CFG.llm_api_key)
    return _client


def _is_transient(exc: Exception) -> bool:
    code = getattr(exc, "status_code", None)
    if code is None:
        resp = getattr(exc, "response", None)
        if resp is not None:
            code = getattr(resp, "status_code", None)
    if isinstance(code, int) and code in _TRANSIENT_CODES:
        return True
    msg = str(exc).lower()
    return any(tok in msg for tok in (
        "timeout", "timed out", "connection", "temporarily",
        " 502", " 503", " 504", " 429",
    ))


def chat(messages: List[Dict], temperature: float = 0.2,
         max_tokens: int = 1024, retries: int = 2,
         **kwargs) -> str:
    """同步调用 chat completion；对 5xx/429/超时自动重试。"""
    last_exc: Optional[Exception] = None
    for attempt in range(retries + 1):
        try:
            resp = get_client().chat.completions.create(
                model=CFG.llm_model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                **kwargs,
            )
            return resp.choices[0].message.content or ""
        except Exception as e:
            last_exc = e
            if attempt < retries and _is_transient(e):
                wait = 1.5 * (2 ** attempt)  # 1.5s, 3s
                print(f"[llm_client] transient error (try {attempt + 1}/"
                      f"{retries + 1}), retry in {wait:.1f}s: {e}")
                time.sleep(wait)
                continue
            break
    assert last_exc is not None
    raise last_exc


def chat_safe(messages: List[Dict], fallback: str = "", **kwargs) -> str:
    """带兜底的 chat：LLM 服务不可用时返回 fallback，方便检索链路不被打断。"""
    try:
        return chat(messages, **kwargs)
    except Exception as e:
        print(f"[llm_client] WARN: LLM call failed: {e}")
        return fallback
