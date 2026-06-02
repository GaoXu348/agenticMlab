"""Intent planning and navigation for wander_chat agents."""
from __future__ import annotations

from random import Random
from typing import TYPE_CHECKING, Any

from easyagent.core.types import Action

from app.engine.agents.profile import AgentProfile
from app.engine.space.pathfinding import astar
from app.engine.core.state import TileCoord
from app.engine.space.walkable import random_walkable_tile, walkable_neighbors, walkable_tiles
from app.engine.core.actions import MoveToRoom, Wait
from app.engine.core.perception import IntraTickSpeechSlice
from app.scenarios.wander_chat.state import (
    GOODBYE_COOLDOWN_TICKS,
    AgentIntent,
    ConversationState,
    WanderAgentState,
)

if TYPE_CHECKING:
    from app.scenarios.wander_chat.facility_tool_registry import Facility


class WanderPlanner:
    def __init__(
        self,
        *,
        rng: Random,
        all_agent_ids: list[str],
        profiles: dict[str, AgentProfile],
    ) -> None:
        self.state = WanderAgentState()
        self._rng = rng
        self._all_agent_ids = all_agent_ids
        self._profiles = profiles

    def record_visit(self, tile: TileCoord) -> None:
        self.state.visited_tiles.add((tile.x, tile.y))

    def update_known_positions(
        self,
        my_tile: TileCoord,
        nearby_agents: tuple[dict[str, Any], ...],
    ) -> None:
        for agent in nearby_agents:
            self.state.last_known_positions[agent["id"]] = TileCoord(
                my_tile.x + int(agent["distance"]), my_tile.y,
            )

    def filter_cooldowns(self, nearby_ids: set[str], tick: int) -> set[str]:
        expired = [
            aid for aid, t in self.state.goodbye_cooldowns.items()
            if tick - t >= GOODBYE_COOLDOWN_TICKS
        ]
        for aid in expired:
            del self.state.goodbye_cooldowns[aid]
        return nearby_ids - set(self.state.goodbye_cooldowns.keys())

    def update_conversation(self, tick: int, nearby_ids: set[str]) -> None:
        if not nearby_ids:
            self.state.conversation = None
            return
        if self.state.conversation is None:
            self.state.conversation = ConversationState(
                partners=nearby_ids,
                started_tick=tick,
            )
        else:
            self.state.conversation.partners = nearby_ids

    def note_speech_said(self) -> None:
        if self.state.conversation:
            self.state.conversation.my_turns += 1

    def validate_intent(self, nearby_ids: set[str]) -> None:
        intent = self.state.intent
        if intent is None:
            return
        if (
            intent.type == "go_find_agent"
            and intent.target_agent
            and intent.target_agent in nearby_ids
        ):
            self.state.intent = AgentIntent(
                type="stay_and_chat",
                target_agent=intent.target_agent,
                reason=f"找到了 {intent.target_agent}",
            )
            return
        # When agent reaches a facility, clear intent so LLM re-engages
        if intent.type == "go_to_facility" and not intent.path:
            self.state.intent = AgentIntent(
                type="at_facility",
                target_agent=intent.target_agent,
                reason=f"到达设施 {intent.target_agent or ''}",
            )
            return
        if not intent.path and intent.type in ("explore", "wander"):
            self.state.intent = None

    def needs_llm_decision(
        self,
        nearby_ids: set[str],
        speech: IntraTickSpeechSlice | None,
    ) -> bool:
        intent = self.state.intent
        conversation = self.state.conversation
        if speech and speech.messages:
            return True
        if nearby_ids and conversation is None:
            return True
        if conversation and conversation.partners & nearby_ids:
            return True
        if intent is None:
            return True
        if intent.type == "stay_and_chat" and not nearby_ids:
            return True
        if intent.path:
            return False
        return True

    def execute_intent(self, tile: TileCoord) -> Action:
        if self.state.intent and self.state.intent.path:
            move = self.pop_path_step()
            if move:
                return move
        neighbors = walkable_neighbors(tile)
        if neighbors:
            target = self._rng.choice(neighbors)
            return MoveToRoom(room_id=f"tile:{target.x},{target.y}", silent=True)
        return Wait()

    def pop_path_step(self) -> Action | None:
        intent = self.state.intent
        if not intent or not intent.path:
            return None
        nxt = intent.path.pop(0)
        is_last = len(intent.path) == 0
        if is_last and self.state.path_origin:
            origin_desc = f"({self.state.path_origin.x},{self.state.path_origin.y})"
            self.state.path_origin = None
            return MoveToRoom(
                room_id=f"tile:{nxt.x},{nxt.y}",
                origin_description=origin_desc,
            )
        return MoveToRoom(room_id=f"tile:{nxt.x},{nxt.y}", silent=True)

    def apply_intention(
        self,
        intention: str,
        target_name: str,
        reason: str,
        tile: TileCoord,
        tick: int,
        target_facility: str = "",
    ) -> None:
        target_id = self._name_to_id(target_name)

        if intention == "go_find_someone" and target_id:
            target_tile = self.state.last_known_positions.get(
                target_id,
                random_walkable_tile(self._rng),
            )
            self._set_path_intent(
                "go_find_agent", tile, target_tile, reason, tick,
                target_agent=target_id,
            )
        elif intention == "go_to_facility":
            from app.scenarios.wander_chat.facility_tool_registry import FACILITIES
            fac = next((f for f in FACILITIES if f.facility_id == target_facility), None)
            if fac:
                self._set_path_intent(
                    "go_to_facility", tile, fac.tile, reason, tick,
                    target_agent=target_facility,
                )
            else:
                self._set_path_intent(
                    "wander", tile, random_walkable_tile(self._rng), reason, tick,
                )
        elif intention == "explore_new_area":
            self._set_path_intent(
                "explore", tile, self._pick_unexplored_tile(), reason, tick,
            )
        elif intention == "say_goodbye_and_leave":
            if self.state.conversation:
                for pid in self.state.conversation.partners:
                    self.state.goodbye_cooldowns[pid] = tick
            self._set_path_intent(
                "wander", tile, random_walkable_tile(self._rng), reason, tick,
            )
            self.state.conversation = None
        elif intention == "stay_here":
            self.state.intent = AgentIntent(
                type="stay_and_chat",
                reason=reason,
                started_tick=tick,
            )
        else:
            self._set_path_intent(
                "wander", tile, random_walkable_tile(self._rng), reason, tick,
            )

    def set_facility_intent(
        self,
        facility: "Facility",
        reason: str,
        tile: TileCoord,
        tick: int,
    ) -> None:
        """Set an intent to navigate to *facility* for tool access."""
        self._set_path_intent(
            "go_to_facility", tile, facility.tile,
            f"前往{facility.display_name}: {reason}", tick,
            target_agent=facility.facility_id,
        )

    def _set_path_intent(
        self,
        intent_type: str,
        origin: TileCoord,
        target: TileCoord,
        reason: str,
        tick: int,
        *,
        target_agent: str | None = None,
    ) -> None:
        self.state.path_origin = origin
        self.state.intent = AgentIntent(
            type=intent_type,
            target_agent=target_agent,
            target_tile=target,
            reason=reason,
            path=astar(origin, target) or [],
            started_tick=tick,
        )

    def _pick_unexplored_tile(self) -> TileCoord:
        unexplored = [
            tile for tile in walkable_tiles()
            if (tile.x, tile.y) not in self.state.visited_tiles
        ]
        if unexplored:
            return self._rng.choice(unexplored)
        return random_walkable_tile(self._rng)

    def _name_to_id(self, name: str) -> str | None:
        low = name.lower().strip()
        for aid in self._all_agent_ids:
            if aid == low:
                return aid
            if aid in self._profiles and self._profiles[aid].name.lower() == low:
                return aid
        return None
