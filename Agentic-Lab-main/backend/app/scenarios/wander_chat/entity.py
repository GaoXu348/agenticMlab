"""AutonomousWanderEntity: agent with inner motivation, A* navigation,
facility-bound tool execution, and self-driven conversations on the Scitown walkable grid."""
from __future__ import annotations

import logging
from random import Random
from typing import Any

from easyagent.core.types import Action, Composite, Perception, SpatialSlice, Speak
from easyagent.events.bus import EventBus
from easyagent.events.types import ToolCalledEvent, ToolResultEvent
from easyagent.model.base import BaseLLM

from app.engine.agents.profile import AgentProfile
from app.engine.memory.agent_memory import AgentMemory
from app.engine.core.actions import MoveToRoom, Wait
from app.engine.core.perception import IntraTickSpeechSlice
from app.engine.core.state import TileCoord
from app.engine.space.pathfinding import astar
from app.world.wander_chat.observation import WanderSlice
from app.scenarios.wander_chat.planner import WanderPlanner
from app.scenarios.wander_chat.prompts import (
    SYSTEM_PROMPT,
    build_state_section,
    build_user_prompt,
)
from app.scenarios.wander_chat.tools import build_tool_schemas
from app.scenarios.wander_chat.facility_tool_registry import (
    find_facility_for_tool,
    find_tool_by_name,
)

log = logging.getLogger(__name__)


class AutonomousWanderEntity:
    def __init__(
        self,
        entity_id: str,
        profile: AgentProfile,
        model: BaseLLM,
        rng: Random,
        all_agent_ids: list[str],
        profiles: dict[str, AgentProfile],
        event_bus: EventBus | None = None,
    ) -> None:
        self._id = entity_id
        self._profile = profile
        self._model = model
        self._all_agent_ids = [a for a in all_agent_ids if a != entity_id]
        self._profiles = profiles
        self._event_bus = event_bus
        self._planner = WanderPlanner(
            rng=rng,
            all_agent_ids=self._all_agent_ids,
            profiles=profiles,
        )

        self.memory = AgentMemory(
            agent_id=entity_id,
            agent_name=profile.name,
            model=model,
            memory_capacity=30,
            compression_threshold=24,
            compress_batch_size=12,
        )

    @property
    def id(self) -> str:
        return self._id

    # ── main entry ──────────────────────────────────────────────────────

    async def act(self, perception: Perception) -> Action | None:
        spatial = perception.of_type(SpatialSlice)
        if spatial is None:
            return Wait()

        lab = perception.of_type(WanderSlice)
        speech = perception.of_type(IntraTickSpeechSlice)
        tile = TileCoord(spatial.position[0], spatial.position[1])
        self._planner.record_visit(tile)

        self._update_known_positions(tile, lab)
        self._ingest_speech(perception.tick, tile, speech)

        nearby_ids: set[str] = set()
        if lab and lab.nearby_agents:
            nearby_ids = {a["id"] for a in lab.nearby_agents}

        effective_nearby = self._planner.filter_cooldowns(
            nearby_ids, perception.tick,
        )

        self._planner.update_conversation(perception.tick, effective_nearby)
        self._planner.validate_intent(effective_nearby)

        if self._planner.needs_llm_decision(effective_nearby, speech):
            return await self._llm_decide(perception.tick, tile, lab, speech)

        return self._planner.execute_intent(tile)

    # ── perception helpers ──────────────────────────────────────────────

    def _update_known_positions(
        self, my_tile: TileCoord, lab: WanderSlice | None,
    ) -> None:
        if not lab or not lab.nearby_agents:
            return
        self._planner.update_known_positions(my_tile, lab.nearby_agents)

    def _ingest_speech(
        self, tick: int, tile: TileCoord,
        speech: IntraTickSpeechSlice | None,
    ) -> None:
        if not speech or not speech.messages:
            return
        for msg in speech.messages:
            self.memory.record_speech_heard(
                tick=tick,
                speaker=msg.sender,
                content=msg.content,
                location=f"tile:{tile.x},{tile.y}",
            )

    # ── LLM decision ────────────────────────────────────────────────────

    async def _llm_decide(
        self,
        tick: int,
        tile: TileCoord,
        lab: WanderSlice | None,
        speech: IntraTickSpeechSlice | None,
    ) -> Action | None:
        state = self._planner.state
        state_section = build_state_section(
            tick=tick,
            tile=tile,
            lab=lab,
            intent=state.intent,
            conversation=state.conversation,
            visited_tiles=state.visited_tiles,
            all_agent_ids=self._all_agent_ids,
            last_known_positions=state.last_known_positions,
            goodbye_cooldowns=state.goodbye_cooldowns,
            profiles=self._profiles,
        )
        system = SYSTEM_PROMPT.format(
            personality_prompt=self._profile.personality_prompt,
            state_section=state_section,
        )

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system},
            {"role": "user", "content": build_user_prompt(
                memory=self.memory,
                lab=lab,
                speech=speech,
                conversation=state.conversation,
                intent=state.intent,
                goodbye_cooldowns=state.goodbye_cooldowns,
                sociability=self._profile.sociability,
            )},
        ]

        other_names = [
            self._profiles[a].name for a in self._all_agent_ids
            if a in self._profiles
        ]

        try:
            response = await self._model.call_with_history(
                messages=messages,
                tools=build_tool_schemas(other_names),
                tool_choice="required",
            )
        except Exception:
            log.exception("LLM call failed for %s", self._id)
            return self._planner.execute_intent(tile)

        if not response.tool_calls:
            return self._planner.execute_intent(tile)

        actions: list[Action] = []

        for tc in response.tool_calls:
            if tc.name == "say":
                content = str(tc.arguments.get("content", "")).strip()
                if content:
                    self.memory.record_speech_said(
                        tick=tick, content=content,
                        target="everyone",
                        location=f"tile:{tile.x},{tile.y}",
                    )
                    actions.append(Speak(content=content, to="everyone"))
                    self._planner.note_speech_said()

            elif tc.name == "set_intention":
                intention = str(tc.arguments.get("intention", "wander_around"))
                target_name = str(tc.arguments.get("target_agent", "")).strip()
                target_facility = str(tc.arguments.get("target_facility", "")).strip()
                reason = str(tc.arguments.get("reason", "")).strip()
                self._planner.apply_intention(
                    intention, target_name, reason, tile, tick,
                    target_facility=target_facility,
                )
                self.memory.record_action(
                    tick=tick,
                    description=f"我决定: {reason} ({intention})",
                    location=f"tile:{tile.x},{tile.y}",
                )

            elif tc.name == "wait":
                actions.append(Wait())

            else:
                # ── Facility tool call ──
                fac_action = await self._try_facility_tool(
                    tc.name, tc.arguments, tick, tile,
                )
                if fac_action is not None:
                    actions.append(fac_action)

        if state.intent and state.intent.path:
            move = self._planner.pop_path_step()
            if move:
                actions.append(move)

        if not actions:
            return self._planner.execute_intent(tile)
        if len(actions) == 1:
            return actions[0]
        return Composite(actions=tuple(actions[:3]))

    # ── Facility tool execution ─────────────────────────────────────

    async def _try_facility_tool(
        self,
        tool_name: str,
        args: dict[str, Any],
        tick: int,
        agent_tile: TileCoord,
    ) -> Action | None:
        """Execute a facility-bound tool with location validation.

        If agent is not within the facility's proximity radius:
          - publish a rejection log via event bus
          - set a ``go_to_facility`` intent so the agent starts pathing
          - return a Speak action with the rejection reason
        If in range:
          - execute tool (mock result for MVP)
          - publish tool_called / tool_result via event bus
          - return a Speak action with the result
        """
        facility = find_facility_for_tool(tool_name)
        if facility is None:
            return None  # unknown tool

        ft = find_tool_by_name(tool_name)
        if ft is None:
            return None

        if not facility.is_agent_in_range(agent_tile):
            # -- REJECTED: too far --
            reason = (
                f"工具「{tool_name}」需要在「{facility.display_name}」使用，"
                f"当前位置 tile({agent_tile.x},{agent_tile.y}) 距离设施 "
                f"tile({facility.tile.x},{facility.tile.y}) 太远 "
                f"(需要曼哈顿距离 ≤ {facility.proximity_radius})"
            )
            if self._event_bus:
                try:
                    await self._event_bus.publish(ToolResultEvent(
                        agent_id=self._id, tool_name=tool_name,
                        result=f"[REJECTED] {reason}",
                    ))
                except Exception:
                    log.debug("publish rejection event failed", exc_info=True)
            # Also submit a log via Sink-like path — the SimWorld.apply for Speak
            # will emit agent.message; we mark it explicitly.
            self.memory.record_action(
                tick=tick,
                description=f"[拒绝] {reason}",
                location=f"tile:{agent_tile.x},{agent_tile.y}",
            )
            # Set path intent to the facility
            self._planner.set_facility_intent(
                facility, reason, agent_tile, tick,
            )
            return Speak(
                content=f"我需要先去「{facility.display_name}」才能使用 {tool_name}。正在前往...",
                to="system",
            )

        # -- IN RANGE: execute tool --
        if self._event_bus:
            try:
                await self._event_bus.publish(ToolCalledEvent(
                    agent_id=self._id, tool_name=tool_name, arguments=args,
                ))
            except Exception:
                log.debug("publish ToolCalledEvent failed", exc_info=True)

        # Mock tool execution (MVP)
        result_text = self._execute_facility_tool_mock(tool_name, args)

        self.memory.record_action(
            tick=tick,
            description=f"[MCP:{tool_name}] {result_text[:200]}",
            location=f"tile:{agent_tile.x},{agent_tile.y}",
        )

        if self._event_bus:
            try:
                await self._event_bus.publish(ToolResultEvent(
                    agent_id=self._id, tool_name=tool_name,
                    result=result_text[:512],
                ))
            except Exception:
                log.debug("publish ToolResultEvent failed", exc_info=True)

        return Speak(content=result_text[:500], to="system")

    @staticmethod
    def _execute_facility_tool_mock(tool_name: str, args: dict[str, Any]) -> str:
        """Mock execution of facility tools for MVP demo."""
        import json

        if tool_name == "search_literature":
            topic = args.get("topic", "perovskite")
            top_k = args.get("top_k", 3)
            return json.dumps({
                "ok": True,
                "topic": topic,
                "papers": [
                    {"title": f"Recent advances in {topic} solar cells", "year": 2024, "doi": "10.1234/example.1"},
                    {"title": f"Stability improvements for {topic} devices", "year": 2023, "doi": "10.1234/example.2"},
                ][:top_k],
                "status": "ok (mock)",
            }, ensure_ascii=False)

        if tool_name == "fetch_paper_info":
            doi = args.get("doi", "10.1234/example.1")
            return json.dumps({
                "ok": True,
                "paper": {
                    "title": "Sample Paper Title",
                    "doi": doi,
                    "authors": "Zhang et al.",
                    "year": 2024,
                    "abstract": "This is a mock abstract for the MVP demo...",
                },
            }, ensure_ascii=False)

        if tool_name == "goldschmidt_tolerance_factor":
            r_a = args.get("r_a", 1.67)
            r_b = args.get("r_b", 1.19)
            r_x = args.get("r_x", 2.2)
            t = (r_a + r_x) / (2**0.5 * (r_b + r_x))
            stable = 0.8 <= t <= 1.0
            return json.dumps({
                "tolerance_factor": round(t, 4),
                "r_a": r_a, "r_b": r_b, "r_x": r_x,
                "is_stable": stable,
                "prediction": "stable perovskite" if stable else "likely non-perovskite",
                "status": "ok (mock)",
            }, ensure_ascii=False)

        if tool_name == "octahedral_factor":
            r_b = args.get("r_b", 1.19)
            r_x = args.get("r_x", 2.2)
            mu = r_b / r_x
            stable = 0.414 <= mu <= 0.732
            return json.dumps({
                "octahedral_factor": round(mu, 4),
                "r_b": r_b, "r_x": r_x,
                "is_stable": stable,
                "prediction": "stable octahedra" if stable else "distorted/unstable",
                "status": "ok (mock)",
            }, ensure_ascii=False)

        return json.dumps({"ok": False, "error": f"unknown tool: {tool_name}"})
