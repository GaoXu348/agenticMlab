"""SimWorld: generic simulation world using easyagent Grid2D with scenario hooks.

observe() → SpatialSlice + IntraTickSpeechSlice + scenario-specific slices via hook
apply()   → built-in handlers (Speak/Move/EndTurn) + scenario action_handlers
seed()    → injects initial task message
"""
from __future__ import annotations

import logging
from typing import Any, Callable

from easyagent.core.types import (
    Action,
    ChatMessage,
    Composite,
    Perception,
    PerceptionSlice,
    SpatialSlice,
    Speak,
    Silent,
)
from easyagent.worlds.spatial import Grid2D

from app.engine.events.sink import EventSink
from app.engine.communication.conversation import ConversationTracker
from app.engine.core.actions import EndTurn, MoveToRoom, Wait
from app.engine.core.perception import IntraTickSpeechSlice
from app.engine.communication.proximity import ProximityGroup
from app.engine.core.state import WorldState

log = logging.getLogger(__name__)

ObserveHook = Callable[["SimWorld", str], tuple[PerceptionSlice, ...]]
ActionHandler = Callable[[str, Action, "SimWorld"], None]


class SimWorld:
    """Generic simulation world with easyagent Grid2D and scenario hooks.

    Base observe() provides SpatialSlice + IntraTickSpeechSlice.
    Scenario observe_hook adds extra PerceptionSlice instances.

    Base apply() handles Speak, Composite, Silent, Wait, MoveToRoom, EndTurn.
    Scenario action_handlers handle custom Action types.
    """

    def __init__(
        self,
        world_state: WorldState,
        sink: EventSink,
        hearing_range: float = 5.0,
        max_ticks: int = 200,
        *,
        observe_hook: ObserveHook | None = None,
        action_handlers: dict[type, ActionHandler] | None = None,
    ) -> None:
        self._world = world_state
        self._sink = sink
        self._hearing_range = hearing_range
        self._max_ticks = max_ticks
        self._tick = 0
        self._ended: set[str] = set()
        self._seed_messages: list[ChatMessage] = []
        self._groups: list[ProximityGroup] = []
        self._agent_group_map: dict[str, ProximityGroup] = {}
        self.conversation_tracker = ConversationTracker()
        self._observe_hook = observe_hook
        self._action_handlers = action_handlers or {}

        self._grid = Grid2D()
        self._sync_grid()

    def _sync_grid(self) -> None:
        for aid, agent in self._world.agents.items():
            self._grid.place(aid, (agent.position.tile.x, agent.position.tile.y))

    @property
    def world_state(self) -> WorldState:
        return self._world

    @property
    def grid(self) -> Grid2D:
        return self._grid

    @property
    def max_ticks(self) -> int:
        return self._max_ticks

    def nearby_details(self, entity_id: str) -> list[dict[str, Any]]:
        """Nearby agent details: id, name, status, carrying, distance."""
        result: list[dict[str, Any]] = []
        for oid in self._grid.neighbors_of(entity_id, self._hearing_range):
            other = self._world.agents.get(oid)
            if other:
                dist = self._grid.distance(entity_id, oid)
                result.append({
                    "id": oid,
                    "name": other.name,
                    "status": other.status,
                    "carrying": other.carrying,
                    "distance": round(dist, 1),
                })
        return result

    # ── group management ───────────────────────────────────────────────

    def set_groups(self, groups: list[ProximityGroup]) -> None:
        self._groups = groups
        self._agent_group_map = {}
        for g in groups:
            for aid in g.agent_ids:
                self._agent_group_map[aid] = g

    def clear_intra_tick_buffers(self) -> None:
        for g in self._groups:
            g.intra_tick_speech.clear()

    def get_agent_group(self, entity_id: str) -> ProximityGroup | None:
        return self._agent_group_map.get(entity_id)

    # ── World protocol ──────────────────────────────────────────────────

    def observe(self, entity_id: str) -> Perception:
        agent = self._world.agents.get(entity_id)
        if not agent:
            raise ValueError(f"Agent {entity_id} not found")

        pos = (agent.position.tile.x, agent.position.tile.y)
        nearby_ids = self._grid.neighbors_of(entity_id, self._hearing_range)

        nearby_id_set = set(nearby_ids)
        group = self._agent_group_map.get(entity_id)
        intra_speech: list[ChatMessage] = []
        if group:
            for msg in group.intra_tick_speech:
                if msg.sender != entity_id and msg.sender in nearby_id_set:
                    intra_speech.append(msg)
        for msg in self._seed_messages:
            intra_speech.append(msg)

        slices: list[PerceptionSlice] = [
            SpatialSlice(position=pos, nearby=nearby_ids),
            IntraTickSpeechSlice(messages=tuple(intra_speech)),
        ]

        if self._observe_hook:
            extra = self._observe_hook(self, entity_id)
            slices.extend(extra)

        return Perception(entity_id=entity_id, tick=self._tick, slices=tuple(slices))

    def apply(self, entity_id: str, action: Action) -> None:
        if action is None or isinstance(action, (Silent, Wait)):
            return

        if isinstance(action, Composite):
            for sub in action.actions:
                self.apply(entity_id, sub)
            return

        handler = self._action_handlers.get(type(action))
        if handler:
            handler(entity_id, action, self)
            return

        if isinstance(action, Speak):
            self._apply_speak(entity_id, action)
        elif isinstance(action, MoveToRoom):
            self._apply_move(entity_id, action)
        elif isinstance(action, EndTurn):
            self._apply_end(entity_id, action)

    def seed(self, content: str, *, sender: str = "user") -> None:
        self._seed_messages.append(
            ChatMessage(sender=sender, content=content, to="*")
        )

    # ── tick management ─────────────────────────────────────────────────

    def set_tick(self, tick: int) -> None:
        self._tick = tick

    def advance_tick(self) -> None:
        self._tick += 1
        self._seed_messages.clear()

    async def commit_tick(self, tick: int) -> None:
        await self._sink.commit_tick(tick)

    @property
    def tick(self) -> int:
        return self._tick

    @property
    def ended_agents(self) -> set[str]:
        return set(self._ended)

    @property
    def sink(self) -> EventSink:
        return self._sink

    # ── built-in action handlers ────────────────────────────────────────

    def _apply_speak(self, entity_id: str, action: Speak) -> None:
        msg = ChatMessage(sender=entity_id, content=action.content, to=action.to)
        group = self._agent_group_map.get(entity_id)
        hearable_by: list[str] | None = None
        if group:
            group.intra_tick_speech.append(msg)
            key = frozenset(group.agent_ids)
            target = action.to if isinstance(action.to, str) and action.to != "*" else None
            self.conversation_tracker.record_speech(entity_id, target, key)
            hearable_by = list(group.agent_ids)

        target_str = "everyone" if action.to == "*" else str(action.to)
        self._sink.submit_log(
            intent="agent_message",
            actor=entity_id,
            payload={"content": action.content, "target": target_str},
            message=f"{entity_id} → {target_str}: {action.content}",
            log_type="agent.message",
            hearable_by=hearable_by,
        )

    def _apply_move(self, entity_id: str, action: MoveToRoom) -> None:
        payload: dict[str, object] = {"target": action.room_id}
        if action.silent:
            payload["silent"] = True
        if action.origin_description:
            payload["origin_description"] = action.origin_description
        self._sink.submit(
            intent="move_to",
            actor=entity_id,
            payload=payload,
        )
        if action.room_id.startswith("tile:"):
            try:
                xs, ys = action.room_id[5:].split(",")
                self._grid.move(entity_id, (int(xs), int(ys)))
            except (ValueError, IndexError):
                pass

    def _apply_end(self, entity_id: str, action: EndTurn) -> None:
        self._ended.add(entity_id)
        self._sink.submit_log(
            intent="end",
            actor=entity_id,
            payload={"reason": action.reason},
            message=f"{entity_id} 完成任务: {action.reason}",
            log_type="agent.action",
        )
