"""集中配置：通过环境变量覆盖，便于本地 Ollama / vLLM / DeepSeek 之间切换。"""
import os
from dataclasses import dataclass


@dataclass
class Config:
    # ---- LLM (OpenAI-compatible) ----
    # Ollama 默认:  http://localhost:11434/v1
    # vLLM 默认:    http://localhost:8000/v1
    # DeepSeek:     https://api.deepseek.com
    llm_base_url: str = os.getenv("LLM_BASE_URL", "http://localhost:11434/v1")
    llm_api_key: str = os.getenv("LLM_API_KEY", "ollama")  # 本地服务一般不验证
    llm_model: str = os.getenv("LLM_MODEL", "qwen2.5:7b")

    # ---- 检索 ----
    search_top_k: int = int(os.getenv("SEARCH_TOP_K", "10"))
    arxiv_max_results: int = int(os.getenv("ARXIV_MAX", "20"))  # 多搜后再 rerank
    # 默认搜索链：逗号分隔，按序尝试，首个非空即返回
    # 可选源: openalex / semantic_scholar / arxiv
    search_chain: str = os.getenv("SEARCH_CHAIN", "openalex,arxiv")
    # OpenAlex 礼貌池：填邮箱可获得更稳定限速
    contact_email: str = os.getenv("CONTACT_EMAIL", "")
    # Semantic Scholar API key（可选）；无 key 时严格 1 rps
    s2_api_key: str = os.getenv("S2_API_KEY", "")

    # ---- 下载 / 缓存 ----
    cache_dir: str = os.getenv("CACHE_DIR", "./cache_pdf")
    download_timeout: int = int(os.getenv("DOWNLOAD_TIMEOUT", "60"))

    # ---- 抽取 ----
    max_chars_per_paper: int = int(os.getenv("MAX_CHARS_PER_PAPER", "8000"))
    extract_images: bool = os.getenv("EXTRACT_IMAGES", "1") == "1"
    max_images_per_paper: int = int(os.getenv("MAX_IMAGES_PER_PAPER", "5"))


CFG = Config()
