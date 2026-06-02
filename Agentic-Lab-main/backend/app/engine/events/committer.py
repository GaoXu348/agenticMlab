"""Committer: validates intents via projection, persists events, writes snapshots."""
from __future__ import annotations

import logging
from typing import Any

from app.engine.events.model import DomainEvent, new_id, now_iso
from app.engine.store.snapshots import maybe_write_world_snapshot
from app.engine.store.postgres import EventLog
from app.engine.events.stager import StagedIntent, StagedLog
from app.engine.core.projection import IntentHandler, IntentRejected, apply_intent, base_intent_handlers
from app.engine.core.state import LogEntry, WorldState

log = logging.getLogger(__name__)


class Committer:
    """Validates staged intents, persists DomainEvents, writes snapshots."""

    def __init__(
        self,
        *,
        log_store: EventLog,
        branch_id: str,
        snapshot_every: int = 50,
        intent_handlers: dict[str, IntentHandler] | None = None,
    ) -> None:
        self._log_store = log_store
        self._branch_id = branch_id
        self._snapshot_every = snapshot_every
        self._seq = 0
        self._last_event_id: str | None = None
        self._intent_handlers = {
            **base_intent_handlers(),
            **(intent_handlers or {}),
        }

    @property
    def last_event_id(self) -> str | None:
        return self._last_event_id

    async def ensure_seq(self) -> None:
        if self._seq == 0:
            await self._log_store.ensure_branch(self._branch_id)
            self._seq = await self._log_store.next_seq(self._branch_id) - 1

    async def commit(
        self,
        *,
        tick: int,
        intents: list[StagedIntent],
        logs: list[StagedLog],
        world: WorldState,
    ) -> tuple[
        list[DomainEvent],
        dict[str, dict[str, Any]],   # agent_patches
        dict[str, dict[str, Any]],   # room_patches
        dict[str, dict[str, Any]],   # task_patches
        list[dict[str, Any]],        # log_entries
    ]:
        """Validate intents, persist events, return patches and log entries."""
        await self.ensure_seq()

        events: list[DomainEvent] = []
        agent_patches: dict[str, dict[str, Any]] = {}
        room_patches: dict[str, dict[str, Any]] = {}
        task_patches: dict[str, dict[str, Any]] = {}
        log_entries: list[dict[str, Any]] = []

        for staged in intents:
            self._seq += 1
            event_id = new_id()
            try:
                result = apply_intent(
                    world, staged.intent, staged.actor, staged.payload,
                    timestamp=f"tick {tick}", event_id=event_id,
                    handlers=self._intent_handlers,
                )
            except IntentRejected as exc:
                log.info("intent rejected: %s", exc)
                events.append(DomainEvent.make(
                    branch_id=self._branch_id, seq=self._seq,
                    parent_event_id=self._last_event_id, frame_id=tick,
                    kind="log", intent="intent_rejected", actor=staged.actor,
                    payload={"intent": staged.intent, "reason": str(exc),
                             "raw_payload": staged.payload},
                ))
                self._last_event_id = events[-1].id
                rej_log = LogEntry(
                    id=f"log_{events[-1].id}", time=f"tick {tick}",
                    type="intent.rejected", source_id=staged.actor,
                    message=f"{staged.actor} 调用 {staged.intent} 被拒绝：{exc}",
                )
                world.logs.append(rej_log)
                log_entries.append(rej_log.to_dict())
                continue

            patch = result.patch
            for ap in patch.get("agents", []) or []:
                agent_patches[ap["id"]] = {**agent_patches.get(ap["id"], {}), **ap}
            for rp in patch.get("rooms", []) or []:
                room_patches[rp["id"]] = {**room_patches.get(rp["id"], {}), **rp}
            for tp in patch.get("tasks", []) or []:
                task_patches[tp["id"]] = {**task_patches.get(tp["id"], {}), **tp}

            events.append(DomainEvent(
                id=event_id, branch_id=self._branch_id, seq=self._seq,
                parent_event_id=self._last_event_id, frame_id=tick,
                timestamp=now_iso(), kind="world", intent=staged.intent,
                actor=staged.actor, payload=staged.payload, world_patch=patch,
            ))
            self._last_event_id = event_id

            if result.log is not None:
                world.logs.append(result.log)
                log_entries.append(result.log.to_dict())

        for slog in logs:
            self._seq += 1
            event_id = new_id()
            events.append(DomainEvent(
                id=event_id, branch_id=self._branch_id, seq=self._seq,
                parent_event_id=self._last_event_id, frame_id=tick,
                timestamp=now_iso(), kind="log", intent=slog.intent,
                actor=slog.actor, payload=slog.payload, world_patch=None,
            ))
            self._last_event_id = event_id
            entry = LogEntry(
                id=f"log_{event_id}", time=f"tick {tick}",
                type=slog.log_type, source_id=slog.actor,
                message=slog.message, hearable_by=slog.hearable_by,
            )
            world.logs.append(entry)
            log_entries.append(entry.to_dict())

        if len(world.logs) > 500:
            world.logs = world.logs[-500:]

        await self._log_store.append_events(events)
        await maybe_write_world_snapshot(
            self._log_store, branch_id=self._branch_id,
            last_event_id=self._last_event_id or new_id(),
            frame_id=tick, world=world.to_dict(), every=self._snapshot_every,
        )

        return events, agent_patches, room_patches, task_patches, log_entries

    async def commit_logs_only(
        self,
        *,
        frame_id: int,
        logs: list[StagedLog],
        world: WorldState,
    ) -> list[dict[str, Any]]:
        """Flush log-only events (fire-and-forget during tick)."""
        await self.ensure_seq()

        events: list[DomainEvent] = []
        log_entries: list[dict[str, Any]] = []

        for slog in logs:
            self._seq += 1
            event_id = new_id()
            events.append(DomainEvent(
                id=event_id, branch_id=self._branch_id, seq=self._seq,
                parent_event_id=self._last_event_id, frame_id=frame_id,
                timestamp=now_iso(), kind="log", intent=slog.intent,
                actor=slog.actor, payload=slog.payload, world_patch=None,
            ))
            self._last_event_id = event_id
            entry = LogEntry(
                id=f"log_{event_id}", time=f"tick {frame_id}",
                type=slog.log_type, source_id=slog.actor,
                message=slog.message, hearable_by=slog.hearable_by,
            )
            world.logs.append(entry)
            log_entries.append(entry.to_dict())

        if len(world.logs) > 500:
            world.logs = world.logs[-500:]

        await self._log_store.append_events(events)
        return log_entries
