"""Snapshot writer convenience.

For now we only track world snapshots (every N ticks). Agent memory snapshots
land in stage D (branching) — kept here as a stub for symmetry.
"""
from __future__ import annotations

from typing import Any

from app.engine.store.postgres import EventLog
from app.engine.events.model import new_id


async def maybe_write_world_snapshot(
    log: EventLog,
    *,
    branch_id: str,
    last_event_id: str,
    frame_id: int,
    world: dict[str, Any],
    every: int,
) -> None:
    if every <= 0 or frame_id % every != 0:
        return
    await log.write_world_snapshot(
        snapshot_id=new_id(),
        branch_id=branch_id,
        at_event_id=last_event_id,
        frame_id=frame_id,
        world=world,
    )


async def write_final_world_snapshot(
    log: EventLog,
    *,
    branch_id: str,
    last_event_id: str,
    frame_id: int,
    world: dict[str, Any],
) -> None:
    """Unconditionally write a world snapshot (used at run stop/finish so
    historical preview can fetch the end-of-run world without replaying)."""
    await log.write_world_snapshot(
        snapshot_id=new_id(),
        branch_id=branch_id,
        at_event_id=last_event_id,
        frame_id=frame_id,
        world=world,
    )
