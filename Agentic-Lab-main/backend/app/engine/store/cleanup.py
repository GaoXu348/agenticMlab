"""Wipe everything tied to runs from PG and Redis.

Triggered by ``LAB_WIPE_ON_BOOT=true``. Designed for the dev environment.
Never invoked silently in production.
"""
from __future__ import annotations

import logging

from app.engine.store.redis import RedisCache
from app.engine.store.postgres import EventLog

log = logging.getLogger(__name__)


async def wipe_all_runs(log_store: EventLog, cache: RedisCache) -> None:
    await log_store.truncate_all()
    redis_world = await cache.scan_delete("lab:world:current:*")
    redis_frames = await cache.scan_delete("lab:frames:*")
    redis_control = await cache.scan_delete("lab:control:*")
    log.warning(
        "wiped all runs: PG truncated; redis keys removed "
        "(world=%d, frames=%d, control=%d)",
        redis_world, redis_frames, redis_control,
    )
