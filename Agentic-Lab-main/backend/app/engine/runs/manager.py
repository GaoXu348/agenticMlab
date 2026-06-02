"""RunManager: lifecycle for concurrent runtime instances ("runs").

A single backend process hosts multiple independent runtimes, one per run.
Each run gets its own ``EventSink`` keyed to a unique ``branch_id`` so
PG / Redis writes are already isolated. RunManager owns the in-memory map of
``run_id → RunHandle`` and bridges:

  - HTTP routes → run-scoped operations (create/list/get/stop/delete/control)
  - Runtime ``RuntimeFinishedEvent`` → DB status update + final snapshot
  - WebSocket observer registration so a deletion can kick attached clients
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Literal

from easyagent.events.types import MessageEvent, RuntimeFinishedEvent

from app.engine.runs import bridge as easyagent_bridge
from app.engine.store.redis import RedisCache
from app.config import settings
from app.engine.events.sink import EventSink
from app.engine.events.model import DomainEvent, new_id
from app.engine.store.snapshots import write_final_world_snapshot
from app.engine.store.postgres import EventLog
from app.engine.scheduling.tick_loop import TickLoop
from app.scenarios.registry import get_scenario

log = logging.getLogger(__name__)


RunStatus = Literal[
    "pending", "running", "paused", "finished", "failed", "interrupted"
]
TERMINAL_STATUSES: tuple[RunStatus, ...] = (
    "finished",
    "failed",
    "interrupted",
)


def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


@dataclass(eq=False)
class ObserverHandle:
    """Registered WebSocket observer; ``cancel`` closes the underlying socket.

    ``eq=False`` keeps the default ``object`` identity hashing so instances
    are usable as set members.
    """
    cancel: Callable[[], None]


@dataclass
class RunHandle:
    run_id: str
    scenario_id: str
    label: str | None
    sink: EventSink
    runtime: TickLoop
    runner_task: asyncio.Task[Any]
    status: RunStatus
    created_at: datetime
    finished_at: datetime | None = None
    finish_event: asyncio.Event = field(default_factory=asyncio.Event)


class UnknownRun(KeyError):
    pass


class RunConflict(Exception):
    """Raised when an operation is illegal in the current run state."""


def _new_run_id() -> str:
    return f"run_{new_id()}"


class RunManager:
    def __init__(
        self,
        *,
        loop: asyncio.AbstractEventLoop | None = None,
        cache: RedisCache,
        log_store: EventLog,
    ) -> None:
        self._loop = loop
        self._cache = cache
        self._log_store = log_store
        self._runs: dict[str, RunHandle] = {}
        self._lock = asyncio.Lock()
        self._observers: dict[str, set[ObserverHandle]] = {}

    def _get_loop(self) -> asyncio.AbstractEventLoop:
        return self._loop or asyncio.get_running_loop()

    # ── public API ───────────────────────────────────────────────────────

    async def create_run(
        self,
        *,
        scenario_id: str,
        label: str | None,
        initial_task: str | None = None,
    ) -> dict[str, Any]:
        scenario = get_scenario(scenario_id)

        run_id = _new_run_id()
        world = scenario.world_factory()

        await self._log_store.insert_run_branch(
            branch_id=run_id,
            name=run_id,
            label=label,
            world_id=scenario_id,
            strategy_id=scenario_id,
            status="running",
        )

        sink = EventSink(
            log_store=self._log_store,
            cache=self._cache,
            branch_id=run_id,
            world=world,
            snapshot_every=settings().lab_snapshot_every_ticks,
            intent_handlers=scenario.intent_handlers,
        )
        await sink.warm_redis()

        # Write initial world snapshot at frame 0 so preview replay has a
        # correct baseline (before any agent actions).
        from app.engine.store.snapshots import write_final_world_snapshot as _write_snap
        await _write_snap(
            self._log_store,
            branch_id=run_id,
            last_event_id=new_id(),
            frame_id=0,
            world=world.to_dict(),
        )

        runtime = scenario.runner_factory(sink)
        easyagent_bridge.install(runtime.bus, sink)

        # Subscribe finish handler before spawning so we can't miss the event.
        def _on_finish(ev: RuntimeFinishedEvent) -> None:
            # Handler runs in the EventBus.publish() awaiter; schedule actual
            # work as a separate task so we don't block the bus.
            self._get_loop().create_task(
                self._on_runtime_finished(run_id, ev.reason or "natural_stop")
            )
        runtime.bus.subscribe(RuntimeFinishedEvent, _on_finish)

        seed_events: list[Any] = []
        if initial_task and initial_task.strip():
            seed_events.append(
                MessageEvent(sender="user", to="*", content=initial_task.strip())
            )

        runner_task = self._get_loop().create_task(runtime.run(seed_events=seed_events))
        handle = RunHandle(
            run_id=run_id,
            scenario_id=scenario_id,
            label=label,
            sink=sink,
            runtime=runtime,
            runner_task=runner_task,
            status="running",
            created_at=_now(),
        )

        async with self._lock:
            self._runs[run_id] = handle

        log.info("run created: %s (scenario=%s)", run_id, scenario_id)
        return self._summary_from_handle(handle)

    def get(self, run_id: str) -> RunHandle:
        try:
            return self._runs[run_id]
        except KeyError as exc:
            raise UnknownRun(run_id) from exc

    async def list_summaries(self) -> list[dict[str, Any]]:
        """Merge in-memory live runs with DB rows; in-memory wins on conflict."""
        db_rows = await self._log_store.list_branches()
        # Skip rows that don't look like runs (legacy rows without world_id).
        # Active runs that aren't in the DB yet should not happen, but we
        # union to be safe.
        live_ids = set(self._runs.keys())
        out: list[dict[str, Any]] = []
        for row in db_rows:
            if row.get("world_id") is None:
                continue
            if row["id"] in live_ids:
                out.append(self._summary_from_handle(self._runs[row["id"]]))
            else:
                out.append(_summary_from_db_row(row))
        # Append any in-memory run not yet visible in DB (extremely unlikely
        # — insert_run_branch is awaited before we add to _runs).
        for run_id in live_ids:
            if not any(o["runId"] == run_id for o in out):
                out.append(self._summary_from_handle(self._runs[run_id]))
        out.sort(key=lambda r: r["createdAt"] or "", reverse=True)
        return out

    async def get_summary(self, run_id: str) -> dict[str, Any]:
        if run_id in self._runs:
            return self._summary_from_handle(self._runs[run_id])
        row = await self._log_store.get_branch(run_id)
        if row is None or row.get("world_id") is None:
            raise UnknownRun(run_id)
        return _summary_from_db_row(row)

    async def patch_label(self, run_id: str, label: str | None) -> dict[str, Any]:
        # Must exist in DB; in-memory mirror updated on the fly.
        existing = await self._log_store.get_branch(run_id)
        if existing is None:
            raise UnknownRun(run_id)
        await self._log_store.set_branch_label(run_id, label)
        if run_id in self._runs:
            self._runs[run_id].label = label
        return await self.get_summary(run_id)

    async def pause(self, run_id: str) -> dict[str, Any]:
        handle = self.get(run_id)
        if handle.status in TERMINAL_STATUSES:
            raise RunConflict(f"run {run_id} is {handle.status}")
        handle.runtime.pause()
        handle.status = "paused"
        await self._log_store.set_branch_status(run_id, "paused")
        return self._summary_from_handle(handle)

    async def play(self, run_id: str) -> dict[str, Any]:
        handle = self.get(run_id)
        if handle.status in TERMINAL_STATUSES:
            raise RunConflict(f"run {run_id} is {handle.status}")
        handle.runtime.resume()
        handle.status = "running"
        await self._log_store.set_branch_status(run_id, "running")
        return self._summary_from_handle(handle)

    async def set_speed(self, run_id: str, tick_interval_ms: int) -> dict[str, Any]:
        handle = self.get(run_id)
        if handle.status in TERMINAL_STATUSES:
            raise RunConflict(f"run {run_id} is {handle.status}")
        handle.runtime.set_tick_interval_ms(tick_interval_ms)
        return self._summary_from_handle(handle)

    async def seed_task(self, run_id: str, content: str) -> str:
        handle = self.get(run_id)
        if handle.status in TERMINAL_STATUSES:
            raise RunConflict(f"run {run_id} is {handle.status}")
        evt = MessageEvent(sender="user", to="*", content=content)
        if handle.runner_task.done():
            # Runtime had stopped (e.g. StopWhenIdle). Restart with this seed.
            handle.runner_task = self._get_loop().create_task(
                handle.runtime.run(seed_events=[evt])
            )
            handle.status = "running"
            await self._log_store.set_branch_status(run_id, "running")
        else:
            await handle.runtime.bus.publish(evt)
        return content

    async def stop(self, run_id: str) -> dict[str, Any]:
        handle = self.get(run_id)
        if handle.status in TERMINAL_STATUSES:
            return self._summary_from_handle(handle)
        handle.runtime.request_stop()
        try:
            await asyncio.wait_for(handle.finish_event.wait(), timeout=2.0)
        except asyncio.TimeoutError:
            log.warning("run %s did not stop in time; cancelling task", run_id)
            handle.runner_task.cancel()
            try:
                # Manually fire the finish handler so we still write the
                # final snapshot + branch status.
                await self._on_runtime_finished(run_id, "cancelled")
            except Exception:  # noqa: BLE001
                log.exception("manual finish for cancelled run %s failed", run_id)
        return self._summary_from_handle(handle)

    async def delete(self, run_id: str) -> None:
        handle_opt = self._runs.get(run_id)
        if handle_opt is not None and handle_opt.status not in TERMINAL_STATUSES:
            raise RunConflict("run is active; stop it first")

        # Verify it exists in DB if not in memory.
        if handle_opt is None:
            row = await self._log_store.get_branch(run_id)
            if row is None or row.get("world_id") is None:
                raise UnknownRun(run_id)

        # Kick attached observers (they'll surface unknown_run to the client).
        await self.kick_observers(run_id)

        await self._log_store.delete_branch_cascade(run_id)
        await self._cache.delete_world(run_id)
        # frames pubsub keys vanish on their own (transient); just to be safe:
        await self._cache.scan_delete(f"lab:frames:{run_id}")

        async with self._lock:
            self._runs.pop(run_id, None)
            self._observers.pop(run_id, None)

        log.info("run deleted: %s", run_id)

    # ── observers ────────────────────────────────────────────────────────

    async def register_observer(self, run_id: str, handle: ObserverHandle) -> None:
        async with self._lock:
            self._observers.setdefault(run_id, set()).add(handle)

    async def unregister_observer(self, run_id: str, handle: ObserverHandle) -> None:
        async with self._lock:
            obs = self._observers.get(run_id)
            if obs is not None:
                obs.discard(handle)
                if not obs:
                    self._observers.pop(run_id, None)

    async def kick_observers(self, run_id: str) -> None:
        async with self._lock:
            obs = list(self._observers.get(run_id, ()))
            self._observers.pop(run_id, None)
        for o in obs:
            try:
                o.cancel()
            except Exception:  # noqa: BLE001
                log.exception("observer cancel failed")

    # ── lifecycle ────────────────────────────────────────────────────────

    async def shutdown(self) -> None:
        """Cancel all running tasks. Used during process teardown."""
        async with self._lock:
            tasks = [h.runner_task for h in self._runs.values() if not h.runner_task.done()]
        for t in tasks:
            t.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    # ── internal ─────────────────────────────────────────────────────────

    async def _on_runtime_finished(self, run_id: str, reason: str) -> None:
        async with self._lock:
            handle = self._runs.get(run_id)
            if handle is None:
                return
            if handle.status in TERMINAL_STATUSES:
                return
            new_status: RunStatus = "failed" if reason == "error" else "finished"
            handle.status = new_status
            handle.finished_at = _now()
            handle.finish_event.set()

        try:
            # Final snapshot of the world for cheap historical preview.
            world = handle.sink.world.to_dict()
            last_event_id = handle.sink.last_event_id or new_id()
            frame_id = handle.runtime.state.tick
            await write_final_world_snapshot(
                self._log_store,
                branch_id=run_id,
                last_event_id=last_event_id,
                frame_id=frame_id,
                world=world,
            )
            # Hard end-of-run marker in the events table.
            seq = await self._log_store.next_seq(run_id)
            await self._log_store.append_events([
                DomainEvent.make(
                    branch_id=run_id,
                    seq=seq,
                    parent_event_id=last_event_id,
                    frame_id=frame_id,
                    kind="log",
                    intent="run.finished",
                    actor="system",
                    payload={"reason": reason, "status": new_status},
                )
            ])
            await self._log_store.set_branch_status(
                run_id,
                new_status,
                finished_at=_now(),
                last_frame_id=frame_id,
            )
        except Exception:  # noqa: BLE001
            log.exception("error during finish bookkeeping for run %s", run_id)

        log.info("run finished: %s (%s, reason=%s)", run_id, new_status, reason)

    def _summary_from_handle(self, h: RunHandle) -> dict[str, Any]:
        return {
            "runId": h.run_id,
            "scenarioId": h.scenario_id,
            "label": h.label,
            "status": h.status,
            "createdAt": h.created_at.isoformat(),
            "finishedAt": h.finished_at.isoformat() if h.finished_at else None,
            "frameCount": h.runtime.state.tick,
            "lastFrameId": h.runtime.state.tick,
        }


def _summary_from_db_row(row: dict[str, Any]) -> dict[str, Any]:
    last_frame_id = int(row.get("last_frame_id") or 0)
    return {
        "runId": row["id"],
        "scenarioId": row.get("world_id") or row.get("strategy_id"),
        "label": row.get("label"),
        "status": row.get("status") or "interrupted",
        "createdAt": row.get("created_at"),
        "finishedAt": row.get("finished_at"),
        "frameCount": last_frame_id,
        "lastFrameId": last_frame_id,
    }
