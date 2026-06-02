"""FastAPI entrypoint.

Replaces the Flask + sidecar-thread architecture. All components share the
same asyncio event loop managed by uvicorn — no threading bridge needed.

Run with ``python -m app.main`` or ``uvicorn app.main:app``.
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import read_routes, run_routes, ws_routes
from app.config import settings
from app.engine.store.cleanup import wipe_all_runs
from app.engine.store.postgres import EventLog
from app.engine.store.redis import RedisCache
from app.engine.runs.manager import RunManager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("app.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    cfg = settings()
    cache = RedisCache(cfg.redis_url)
    log_store = EventLog(cfg.pg_dsn)

    if cfg.lab_wipe_on_boot:
        log.warning("LAB_WIPE_ON_BOOT=true — wiping all runs")
        await wipe_all_runs(log_store, cache)

    swept = await log_store.mark_running_branches_interrupted_on_boot()
    if swept:
        log.info("marked %d stale branch rows as interrupted on boot", swept)

    runs = RunManager(cache=cache, log_store=log_store)

    app.state.cache = cache
    app.state.log_store = log_store
    app.state.runs = runs

    async def heartbeat() -> None:
        while True:
            try:
                await cache.heartbeat()
            except Exception:
                pass
            await asyncio.sleep(3)

    hb_task = asyncio.create_task(heartbeat())

    log.info("Lab backend ready on %s:%s", cfg.host, cfg.port)

    yield

    hb_task.cancel()
    await runs.shutdown()


app = FastAPI(title="AgentLab", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(read_routes.router)
app.include_router(run_routes.router)
app.include_router(ws_routes.router)


def main() -> None:
    import uvicorn
    cfg = settings()
    uvicorn.run(
        "app.main:app",
        host=cfg.host,
        port=cfg.port,
        log_level="info",
    )


if __name__ == "__main__":
    main()
