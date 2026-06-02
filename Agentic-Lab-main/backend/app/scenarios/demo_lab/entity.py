"""LabEntity: LLM-driven entity for the demo lab.

Receives Perception, builds a prompt from agent memory + current observation,
calls the LLM with tool-use, and returns a typed Action.
"""
from __future__ import annotations

import logging
from typing import Any

from easyagent.core.types import Action, Composite, Perception, Speak
from easyagent.model.base import BaseLLM
from easyagent.tool.manager import ToolManager

from app.engine.memory.agent_memory import AgentMemory
from app.engine.core.actions import EndTurn, MoveToRoom, Wait
from app.engine.core.perception import IntraTickSpeechSlice
from app.world.demo_lab.actions import Deliver, Pack, Pickup, Produce
from app.world.demo_lab.observation import LabSlice, build_observation

log = logging.getLogger(__name__)


def _parse_tool_call(name: str, args: dict[str, Any]) -> Action | None:
    if name == "move_to":
        return MoveToRoom(room_id=args.get("room_id", ""))
    elif name == "pickup":
        return Pickup(item_type=args.get("item_type", ""))
    elif name == "deliver":
        return Deliver()
    elif name == "pack":
        return Pack()
    elif name == "produce":
        return Produce()
    elif name == "say":
        return Speak(content=args.get("content", ""), to=args.get("to", "*"))
    elif name == "end_turn":
        return EndTurn(reason=args.get("reason", ""))
    elif name == "wait":
        return Wait()
    return None


def _action_description(action: Action) -> str:
    if isinstance(action, MoveToRoom):
        return f"我移动到了 {action.room_id}"
    elif isinstance(action, Pickup):
        return f"我采集了 {action.item_type}"
    elif isinstance(action, Deliver):
        return "我交付了携带的物品"
    elif isinstance(action, Pack):
        return "我在仓库打包了一个零件"
    elif isinstance(action, Produce):
        return "我在加工处生产了一个产品"
    elif isinstance(action, EndTurn):
        return f"我结束了行动: {action.reason}"
    elif isinstance(action, Wait):
        return "我等待了一回合"
    return "我执行了一个动作"


class LabEntity:
    """LLM-driven entity with memory-based prompting."""

    def __init__(
        self,
        entity_id: str,
        name: str,
        model: BaseLLM,
        system_prompt: str,
        memory: AgentMemory,
        tool_manager: ToolManager,
    ) -> None:
        self._id = entity_id
        self._name = name
        self._model = model
        self._system_prompt = system_prompt
        self.memory = memory
        self._tools = tool_manager

    @property
    def id(self) -> str:
        return self._id

    async def act(self, perception: Perception) -> Action | None:
        speech = perception.of_type(IntraTickSpeechSlice)
        if speech and speech.messages:
            for m in speech.messages:
                self.memory.record_speech_heard(
                    tick=perception.tick,
                    speaker=m.sender,
                    content=m.content,
                    location=perception.of_type(LabSlice).current_room_id if perception.of_type(LabSlice) else "",
                )

        memory_text = self.memory.build_prompt_sections()
        observation = build_observation(perception)
        user_content = f"{memory_text}\n\n{observation}"

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": self._system_prompt},
            {"role": "user", "content": user_content},
        ]

        try:
            response = await self._model.call_with_history(
                messages=messages,
                tools=self._tools.get_schema(),
                tool_choice="required",
            )
        except Exception:
            log.exception("LLM call failed for %s", self._id)
            return Wait()

        if not response.tool_calls:
            content = (response.content or "").strip()
            if content:
                self.memory.record_speech_said(
                    tick=perception.tick, content=content,
                    location=perception.of_type(LabSlice).current_room_id if perception.of_type(LabSlice) else "",
                )
                return Speak(content=content)
            return Wait()

        actions: list[Action] = []
        lab = perception.of_type(LabSlice)
        loc = lab.current_room_id if lab else ""

        for tc in response.tool_calls:
            action = _parse_tool_call(tc.name, tc.arguments)
            if action is None:
                continue
            actions.append(action)
            if isinstance(action, Speak):
                self.memory.record_speech_said(
                    tick=perception.tick,
                    content=action.content,
                    target=action.to,
                    location=loc,
                )
            else:
                self.memory.record_action(
                    tick=perception.tick,
                    description=_action_description(action),
                    location=loc,
                )

        if not actions:
            return Wait()
        if len(actions) == 1:
            return actions[0]
        return Composite(actions=tuple(actions))
