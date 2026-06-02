"""WebSocket route: stream WorldFrames from Redis pub/sub.

Live mode only. Replay uses /api/snapshot + /api/frames REST flow.
"""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.engine.runs.manager import ObserverHandle, UnknownRun

log = logging.getLogger(__name__)

router = APIRouter()


def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


@router.websocket("/ws/observe")
async def observe(
    ws: WebSocket,
    runId: str = Query(None),
    branch: str = Query(None),
    mode: str = Query("live"),
) -> None:
    await ws.accept()
    run_id = runId or branch
    state = ws.app.state

    if not run_id:
        await ws.send_json({"type": "error", "reason": "runId required"})
        await ws.close()
        return

    if mode != "live":
        await ws.send_json({"type": "error", "reason": "replay mode not supported"})
        await ws.close()
        return

    try:
        handle = state.runs.get(run_id)
    except UnknownRun:
        row = await state.log_store.get_branch(run_id)
        if row is None or row.get("world_id") is None:
            await ws.send_json({"type": "error", "reason": "unknown_run"})
            await ws.close()
            return
        handle = None

    try:
        world = await state.cache.get_world(run_id)
    except Exception:
        world = None
    if world is None and handle is not None:
        world = handle.sink.world.to_dict()
    if world is None:
        world = {"agents": {}, "rooms": {}, "tasks": {}, "logs": []}

    frame_id = handle.runtime.state.tick if handle is not None else 0
    await ws.send_json({
        "type": "snapshot",
        "payload": {
            "snapshotId": f"snap_{run_id}_{frame_id}",
            "frameId": frame_id,
            "timestamp": _now_iso(),
            "branchId": run_id,
            "world": world,
        },
    })

    kicked = asyncio.Event()

    def _cancel() -> None:
        kicked.set()

    observer = ObserverHandle(cancel=_cancel)
    await state.runs.register_observer(run_id, observer)

    async def _pump_frames() -> None:
        try:
            async for frame in state.cache.subscribe_frames(run_id):
                await ws.send_json({"type": "frame", "payload": frame})
        except (asyncio.CancelledError, WebSocketDisconnect):
            pass
        except Exception:
            log.debug("frame pump error", exc_info=True)

    pump_task = asyncio.create_task(_pump_frames())

    try:
        while not kicked.is_set():
            try:
                raw = await asyncio.wait_for(ws.receive_text(), timeout=1.0)
                msg = json.loads(raw)
                if msg.get("type") == "ping":
                    await ws.send_json({"type": "pong"})
            except asyncio.TimeoutError:
                continue
            except (WebSocketDisconnect, RuntimeError):
                break
    except Exception:
        log.debug("ws observe loop ended", exc_info=True)
    finally:
        pump_task.cancel()
        try:
            await pump_task
        except (asyncio.CancelledError, Exception):
            pass
        await state.runs.unregister_observer(run_id, observer)
        try:
            await ws.close()
        except Exception:
            pass
