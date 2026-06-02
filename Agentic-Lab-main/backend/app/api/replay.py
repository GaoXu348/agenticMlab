"""Replay helpers: turn a flat event list into renderable WorldFrames."""
from __future__ import annotations

from typing import Any


def group_events_into_frames(events: list[dict[str, Any]], branch_id: str) -> list[dict[str, Any]]:
    """Re-pack events (sorted by seq) into per-tick WorldFrame dicts.

    Events with the same backend ``frame_id`` are simultaneous for rendering:
    agent movements in that batch should start together, while logs preserve
    their original sequence inside the frame.
    """
    frames_by_id: dict[int, dict[str, Any]] = {}

    for ev in events:
        frame_id = int(ev.get("frame_id") or ev.get("seq") or 0)
        frame = frames_by_id.get(frame_id)
        if frame is None:
            frame = {
                "frameId": frame_id,
                "timestamp": ev.get("timestamp"),
                "branchId": branch_id,
                "agents": [],
                "rooms": [],
                "tasks": [],
                "logs": [],
                "_agent_patches": {},
                "_room_patches": {},
                "_task_patches": {},
            }
            frames_by_id[frame_id] = frame

        kind = ev.get("kind")
        if kind == "world":
            patch = ev.get("world_patch") or {}
            for ap in patch.get("agents", []) or []:
                _merge_patch(frame["_agent_patches"], ap)
            for rp in patch.get("rooms", []) or []:
                _merge_patch(frame["_room_patches"], rp)
            for tp in patch.get("tasks", []) or []:
                _merge_patch(frame["_task_patches"], tp)

        log_msg = _summarize(ev)
        if log_msg is not None:
            frame["logs"].append({
                "id": f"log_{ev['id']}",
                "time": f"tick {ev.get('frame_id', '?')}",
                "type": _log_type(ev),
                "sourceId": ev.get("actor"),
                "message": log_msg,
            })

    frames: list[dict[str, Any]] = []
    for frame in sorted(frames_by_id.values(), key=lambda f: int(f["frameId"])):
        frame["agents"] = list(frame.pop("_agent_patches").values())
        frame["rooms"] = list(frame.pop("_room_patches").values())
        frame["tasks"] = list(frame.pop("_task_patches").values())
        frames.append(frame)

    return frames


def _merge_patch(target: dict[str, dict[str, Any]], patch: dict[str, Any]) -> None:
    patch_id = patch.get("id")
    if not isinstance(patch_id, str):
        return
    target[patch_id] = {**target.get(patch_id, {}), **patch}


def _log_type(ev: dict[str, Any]) -> str:
    kind = ev.get("kind")
    intent = ev.get("intent", "")
    if kind == "world":
        return f"agent.{intent}"
    if intent == "agent_message":
        return "agent.message"
    if intent == "tool_called":
        return "agent.tool_called"
    if intent == "tool_result":
        return "agent.tool_result"
    if intent == "intent_rejected":
        return "intent.rejected"
    return f"event.{intent}"


def _summarize(ev: dict[str, Any]) -> str | None:
    kind = ev.get("kind")
    intent = ev.get("intent", "")
    actor = ev.get("actor") or "system"
    payload = ev.get("payload") or {}

    if kind == "world":
        if intent == "move_to":
            return f"{actor} 移动到 {payload.get('target')}"
        if intent == "pickup_water":
            return f"{actor} 在井旁打了一桶水"
        if intent == "pickup_ore":
            return f"{actor} 在矿场采了一块矿石"
        if intent == "deliver":
            return f"{actor} 交付了携带的物品"
        if intent == "deliver_water":
            return f"{actor} 把水倒入水库"
        if intent == "pack":
            return f"{actor} 在仓库打包了一个零件"
        if intent == "produce":
            return f"{actor} 在加工处生产了一个产品"
        return f"{actor}.{intent}"

    if intent == "agent_message":
        to = payload.get("to", "*")
        content = (payload.get("content") or "")[:120]
        return f"{actor} → {to}: {content}"
    if intent == "tool_called":
        return f"{actor} 调用工具 {payload.get('tool')}"
    if intent == "tool_result":
        result = (payload.get("result") or "")[:80]
        return f"{actor}.{payload.get('tool')} → {result}"
    if intent == "intent_rejected":
        return f"{actor} 调用 {payload.get('intent')} 被拒绝：{payload.get('reason')}"
    return None
