"""Observation layer for demo_lab: LabSlice, observe hook, and text assembly."""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from easyagent.core.types import ChatMessage, Perception, PerceptionSlice

from app.engine.core.perception import IntraTickSpeechSlice

if TYPE_CHECKING:
    from app.engine.world import SimWorld


@dataclass(frozen=True)
class LabSlice(PerceptionSlice):
    """Demo-lab-specific perception: carrying, room, progress, etc."""
    carrying: str | None = None
    current_room_id: str = ""
    current_room_type: str = ""
    all_rooms: tuple[dict[str, Any], ...] = ()
    nearby_agents: tuple[dict[str, Any], ...] = ()
    goal: str = ""
    workshop_progress: str = ""
    max_ticks: int = 200
    is_newcomer: bool = False
    was_addressed: bool = False
    addressed_by: str | None = None


def demo_lab_observe_hook(world: SimWorld, entity_id: str) -> tuple[PerceptionSlice, ...]:
    """Build demo-lab-specific LabSlice for SimWorld.observe()."""
    ws = world.world_state
    agent = ws.agents.get(entity_id)
    if not agent:
        return ()

    room = ws.rooms.get(agent.current_room_id)
    nearby = world.nearby_details(entity_id)

    group = world.get_agent_group(entity_id)
    is_newcomer = False
    was_addressed = False
    addressed_by: str | None = None
    if group:
        key = frozenset(group.agent_ids)
        state = world.conversation_tracker._states.get(key)
        if state:
            is_newcomer = entity_id in state.newcomers
            if state.last_addressed == entity_id:
                was_addressed = True
                addressed_by = state.last_speaker

    all_rooms: list[dict[str, Any]] = []
    for r in ws.rooms.values():
        rd: dict[str, Any] = {"id": r.id, "name": r.name, "type": r.type}
        if r.payload:
            rd["payload"] = dict(r.payload)
        all_rooms.append(rd)

    storage = ws.rooms.get("storage")
    factory = ws.rooms.get("factory")
    wp_parts: list[str] = []
    if storage and storage.payload:
        sp = storage.payload
        wp_parts.append(f"仓库: 水={sp.get('water_stored', 0)} 矿={sp.get('ore_stored', 0)}")
    if factory and factory.payload:
        fp = factory.payload
        wp_parts.append(f"加工处: 零件={fp.get('parts_stored', 0)} 产品={fp.get('products', 0)}/{fp.get('capacity', 5)}")

    return (LabSlice(
        carrying=agent.carrying,
        current_room_id=agent.current_room_id,
        current_room_type=room.type if room else "",
        all_rooms=tuple(all_rooms),
        nearby_agents=tuple(nearby),
        goal="协作完成多步生产：采水/矿→存仓库→打包零件→送加工处→生产产品（目标5个）",
        workshop_progress=" | ".join(wp_parts),
        max_ticks=world.max_ticks,
        is_newcomer=is_newcomer,
        was_addressed=was_addressed,
        addressed_by=addressed_by,
    ),)


def build_observation(perception: Perception) -> str:
    lab = perception.of_type(LabSlice)
    speech = perception.of_type(IntraTickSpeechSlice)

    parts: list[str] = [f"[Tick {perception.tick}/{lab.max_ticks if lab else '?'}] 当前状态:"]

    if lab:
        parts.append(f"位置: {lab.current_room_id} ({lab.current_room_type})")
        parts.append(f"携带: {lab.carrying or '无'}")
        if lab.is_newcomer:
            parts.append("（你刚到达这里）")
        if lab.was_addressed and lab.addressed_by:
            parts.append(f"（{lab.addressed_by} 刚才在对你说话）")
        if lab.nearby_agents:
            agents_str = ", ".join(
                f"{a['name']}(carrying={a.get('carrying', '无')}, dist={a['distance']})"
                for a in lab.nearby_agents
            )
            parts.append(f"附近的人: {agents_str}")
        else:
            parts.append("附近: 没有人")
        rooms_str = ", ".join(
            f"{r['id']}({r['name']}" + (f", {r.get('payload', {})}" if r.get("payload") else "") + ")"
            for r in lab.all_rooms
        )
        parts.append(f"地点: {rooms_str}")
        if lab.workshop_progress:
            parts.append(f"生产进度: {lab.workshop_progress}")

    if speech and speech.messages:
        parts.append("刚才听到的话:")
        for m in speech.messages:
            target = f" (对{m.to})" if m.to != "*" else ""
            parts.append(f"  {m.sender}{target}: {m.content}")

    parts.append("选择你的行动。你可以同时说话和做一个动作。")
    return "\n".join(parts)
