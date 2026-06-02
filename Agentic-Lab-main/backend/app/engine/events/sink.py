"""EventSink: facade composing Stager → Committer → Redis publish."""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from app.engine.events.model import new_id, now_iso
from app.engine.store.postgres import EventLog
from app.engine.store.redis import RedisCache
from app.engine.events.committer import Committer
from app.engine.core.projection import IntentHandler
from app.engine.events.stager import Stager
from app.engine.core.state import WorldState

log = logging.getLogger(__name__)


class EventSink:
    """Composes Stager + Committer + Redis publish (Publisher inlined)."""

    def __init__(
        self,
        *,
        log_store: EventLog,
        cache: RedisCache,
        branch_id: str,
        world: WorldState,
        snapshot_every: int = 50,
        intent_handlers: dict[str, IntentHandler] | None = None,
    ) -> None:
        self._world = world
        self._branch_id = branch_id
        self._cache = cache
        self._lock = asyncio.Lock()
        self._last_committed_tick = 0

        self._stager = Stager()
        self._committer = Committer(
            log_store=log_store,
            branch_id=branch_id,
            snapshot_every=snapshot_every,
            intent_handlers=intent_handlers,
        )

    # ── properties ─────────────────────────────────────────────────────

    @property
    def world(self) -> WorldState:
        return self._world

    @property
    def branch_id(self) -> str:
        return self._branch_id

    @property
    def last_event_id(self) -> str | None:
        return self._committer.last_event_id

    # ── stage ────────────────────────────────────────────────────────────

    def submit(
        self,
        *,
        intent: str,
        actor: str,
        payload: dict[str, Any] | None = None,
    ) -> str:
        token = new_id()
        self._stager.submit(intent=intent, actor=actor, payload=payload)
        return token

    def submit_log(
        self,
        *,
        intent: str,
        actor: str | None,
        message: str,
        payload: dict[str, Any] | None = None,
        log_type: str | None = None,
        hearable_by: list[str] | None = None,
    ) -> None:
        self._stager.submit_log(
            intent=intent, actor=actor, message=message,
            payload=payload, log_type=log_type, hearable_by=hearable_by,
        )
        try:
            asyncio.get_running_loop().create_task(self._flush_logs())
        except RuntimeError:
            pass

    async def _flush_logs(self) -> None:
        async with self._lock:
            await self._flush_logs_locked()

    async def _flush_logs_locked(self) -> None:
        logs = self._stager.drain_logs()
        if not logs:
            return

        frame_id = self._last_committed_tick + 1
        log_entries = await self._committer.commit_logs_only(
            frame_id=frame_id, logs=logs, world=self._world,
        )

        frame = self._build_frame(
            frame_id=frame_id, branch_id=self._branch_id,
            agents=[], rooms=[], tasks=[], logs=log_entries,
        )
        await self._cache.publish_frame(self._branch_id, frame)

    # ── commit ───────────────────────────────────────────────────────────

    async def commit_tick(self, tick: int) -> dict[str, Any] | None:
        async with self._lock:
            return await self._commit_tick_locked(tick)

    async def _commit_tick_locked(self, tick: int) -> dict[str, Any] | None:
        if tick <= self._last_committed_tick:
            return None

        intents, logs = self._stager.drain()
        if not intents and not logs:
            self._last_committed_tick = tick
            return None

        events, agent_patches, room_patches, task_patches, log_entries = (
            await self._committer.commit(
                tick=tick, intents=intents, logs=logs, world=self._world,
            )
        )

        frame = self._build_frame(
            frame_id=tick, branch_id=self._branch_id,
            agents=list(agent_patches.values()),
            rooms=list(room_patches.values()),
            tasks=list(task_patches.values()),
            logs=log_entries,
        )

        await self._cache.set_world(self._branch_id, self._world.to_dict())
        await self._cache.publish_frame(self._branch_id, frame)

        self._last_committed_tick = tick
        return frame

    # ── snapshot helpers ─────────────────────────────────────────────────

    async def warm_redis(self) -> None:
        await self._cache.set_world(self._branch_id, self._world.to_dict())

    # ── frame building (inlined from Publisher) ──────────────────────────

    @staticmethod
    def _build_frame(
        *,
        frame_id: int,
        branch_id: str,
        agents: list[dict[str, Any]],
        rooms: list[dict[str, Any]],
        tasks: list[dict[str, Any]],
        logs: list[dict[str, Any]],
    ) -> dict[str, Any]:
        return {
            "frameId": frame_id,
            "timestamp": now_iso(),
            "branchId": branch_id,
            "agents": agents,
            "rooms": rooms,
            "tasks": tasks,
            "logs": logs,
        }
