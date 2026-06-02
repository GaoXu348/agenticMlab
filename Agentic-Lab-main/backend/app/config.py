"""Application configuration via environment variables.

Loaded once per process; safe to import from anywhere.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


_BACKEND_DIR = Path(__file__).resolve().parents[2]
_REPO_DIR = _BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(_REPO_DIR / ".env", _BACKEND_DIR / ".env"),
        extra="ignore",
    )

    # Postgres
    pg_dsn: str = "postgresql+asyncpg://lab:lab@postgres:5432/lab"
    pg_dsn_sync: str = "postgresql+psycopg2://lab:lab@postgres:5432/lab"

    # Redis
    redis_url: str = "redis://redis:6379/0"

    # LLM (api_key / base_url 等通过 backend/easyagent.yaml 配置；
    # 这里只挑一个 yaml 里的 key 当默认模型名。)
    litellm_model: str = "gpt-4o-mini"

    # Lab runtime
    lab_tick_interval_ms: int = 400
    lab_snapshot_every_ticks: int = 50
    lab_max_ticks_per_run: int = 200
    lab_default_branch: str = "main"  # legacy; no longer authoritative
    lab_log_llm: bool = False
    lab_wipe_on_boot: bool = False    # nukes PG + Redis on startup (dev only)

    # Communication & memory
    lab_hearing_range: float = 5.0
    lab_memory_capacity: int = 50
    lab_compression_threshold: int = 40

    # Server
    host: str = "0.0.0.0"
    port: int = 8000


@lru_cache
def settings() -> Settings:
    return Settings()
