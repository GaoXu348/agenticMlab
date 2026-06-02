"""Read routes: cross-run reads (snapshot / events / frames) and liveness."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse

from app.api.replay import group_events_into_frames
from app.engine.runs.manager import UnknownRun

router = APIRouter()


def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


@router.get("/api/health")
async def health(request: Request) -> dict[str, Any]:
    state = request.app.state
    try:
        alive = await state.cache.is_alive()
    except Exception:
        alive = False
    return {
        "ok": True,
        "heartbeat": alive,
        "runCount": len(state.runs._runs),
    }


@router.get("/api/snapshot", response_model=None)
async def snapshot(
    request: Request,
    runId: str = Query(...),
    mode: str = Query("latest"),
) -> dict[str, Any] | JSONResponse:
    state = request.app.state

    if mode == "initial":
        snap_row = await state.log_store.earliest_world_snapshot(runId)
        if snap_row is not None:
            frame_id, world = snap_row
        else:
            frame_id = 0
            world = {"agents": {}, "rooms": {}, "tasks": {}, "logs": []}
        return {
            "snapshotId": f"snap_{runId}_{frame_id}",
            "frameId": frame_id,
            "timestamp": _now_iso(),
            "branchId": runId,
            "world": world,
        }

    world = await state.cache.get_world(runId)
    try:
        handle = state.runs.get(runId)
        frame_id = handle.runtime.state.tick
        if world is None:
            world = handle.sink.world.to_dict()
    except UnknownRun:
        row = await state.log_store.get_branch(runId)
        if row is None or row.get("world_id") is None:
            return JSONResponse({"error": f"unknown run: {runId}"}, status_code=404)
        frame_id = int(row.get("last_frame_id") or 0)
        if world is None:
            snap_row = await state.log_store.latest_world_snapshot(runId)
            if snap_row is not None:
                frame_id, world = snap_row
            else:
                world = {"agents": {}, "rooms": {}, "tasks": {}, "logs": []}

    return {
        "snapshotId": f"snap_{runId}_{frame_id}",
        "frameId": frame_id,
        "timestamp": _now_iso(),
        "branchId": runId,
        "world": world,
    }


@router.get("/api/events")
async def events(
    request: Request,
    runId: str = Query(...),
    from_frame: int | None = Query(None),
    to_frame: int | None = Query(None),
    actor: str | None = Query(None),
    limit: int = Query(1000),
) -> dict[str, Any]:
    state = request.app.state
    rows = await state.log_store.events_in_range(
        runId, from_frame=from_frame, to_frame=to_frame,
        actor=actor, limit=limit,
    )
    return {"runId": runId, "events": rows}


@router.get("/api/frames")
async def frames(
    request: Request,
    runId: str = Query(...),
    from_frame: int = Query(...),
    to_frame: int = Query(...),
) -> dict[str, Any]:
    state = request.app.state
    rows = await state.log_store.events_in_range(
        runId, from_frame=from_frame, to_frame=to_frame, limit=10_000,
    )
    return {
        "runId": runId,
        "frames": group_events_into_frames(rows, runId),
    }
