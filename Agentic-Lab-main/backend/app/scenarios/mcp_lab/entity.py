"""MCPLabEntity: single-agent LLM entity with MCP tool execution fallback."""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from easyagent.core.types import Action, Composite, Perception, Speak
from easyagent.events.bus import EventBus
from easyagent.events.types import ToolCalledEvent, ToolResultEvent
from easyagent.mcp.base import MCPConnectionError
from easyagent.model.base import BaseLLM
from easyagent.tool.manager import ToolManager

from app.engine.memory.agent_memory import AgentMemory
from app.engine.core.actions import Wait
from app.world.demo_lab.observation import LabSlice, build_observation
from app.scenarios.demo_lab.entity import _parse_tool_call

logger = logging.getLogger(__name__)

# Tools whose ``download`` parameter is force-disabled in MVP.
_NO_DOWNLOAD_TOOLS = {"retrieve_and_extract", "fetch_paper_by_doi", "fetch_papers_by_dois"}


class MCPLabEntity:
    """LLM-driven entity that delegates unknown tool calls to MCP servers."""

    def __init__(
        self,
        entity_id: str,
        name: str,
        model: BaseLLM,
        system_prompt: str,
        memory: AgentMemory,
        tool_manager: ToolManager,
        event_bus: EventBus | None = None,
    ) -> None:
        self._id = entity_id
        self._name = name
        self._model = model
        self._system_prompt = system_prompt
        self.memory = memory
        self._tools = tool_manager
        self._event_bus = event_bus

        self._mcp_ready = False
        self._mcp_lock = asyncio.Lock()
        self._mcp_timeout = 30

    @property
    def id(self) -> str:
        return self._id

    # -- MCP lazy init -------------------------------------------------------

    async def _ensure_mcp_ready(self) -> None:
        """Lazy-register MCP tools on first call. Idempotent + concurrency-safe.

        Sets ``_mcp_ready = True`` regardless of outcome to prevent repeated
        re-initialisation storms when an MCP server is permanently down.
        """
        if self._mcp_ready:
            return
        async with self._mcp_lock:
            if self._mcp_ready:
                return
            from app.scenarios.mcp_lab.tools import populate_mcp_tools

            try:
                ok = await populate_mcp_tools(self._tools)
                logger.info("MCP lazy init complete: servers=%s", ok)
            except Exception:
                logger.exception("MCP lazy init failed")
            finally:
                self._mcp_ready = True

    # -- main entry ----------------------------------------------------------

    async def act(self, perception: Perception) -> Action | None:
        await self._ensure_mcp_ready()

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
                tool_choice="auto",
            )
        except Exception:
            logger.exception("LLM call failed for %s", self._id)
            return Wait()

        if not response.tool_calls:
            content = (response.content or "").strip()
            if content:
                return Speak(content=content)
            return Wait()

        lab = perception.of_type(LabSlice)
        loc = lab.current_room_id if lab else ""
        actions: list[Action] = []

        for tc in response.tool_calls:
            action = _parse_tool_call(tc.name, tc.arguments)
            if action is None:
                action = await self._try_mcp_tool(tc.name, tc.arguments,
                                                   tick=perception.tick, loc=loc)
                # _try_mcp_tool handles its own memory recording + events
            elif action is not None:
                # domain action (from _parse_tool_call) — minimal recording
                self.memory.record_action(
                    tick=perception.tick,
                    description=f"[{tc.name}] {action.__class__.__name__}",
                    location=loc,
                )
            if action is not None:
                actions.append(action)

        if not actions:
            return Wait()
        if len(actions) == 1:
            return actions[0]
        return Composite(actions=tuple(actions))

    # -- MCP tool execution --------------------------------------------------

    async def _try_mcp_tool(
        self, name: str, args: dict[str, Any], tick: int, loc: str
    ) -> Action | None:
        """Execute *name* as an MCP tool with timeout, events, error handling,
        and memory recording — all in one place so ``act()`` never double-writes.

        Returns a ``Speak(to="system")`` action carrying the result text, or
        ``None`` when *name* is unknown.
        """
        tool = self._tools.get(name)
        if tool is None:
            return None

        # -- hard rule: force download=False for anti-blocking --
        if name in _NO_DOWNLOAD_TOOLS and args.get("download", False):
            logger.warning("MCP '%s': forcing download=False (MVP anti-block)", name)
            args = {**args, "download": False}

        # -- publish ToolCalledEvent --
        if self._event_bus:
            try:
                await self._event_bus.publish(
                    ToolCalledEvent(agent_id=self._id, tool_name=name, arguments=args)
                )
            except Exception:
                logger.debug("publish ToolCalledEvent failed", exc_info=True)

        # -- execute with timeout --
        try:
            result_text = await asyncio.wait_for(
                tool.execute(**args), timeout=self._mcp_timeout,
            )
        except asyncio.TimeoutError:
            logger.warning("MCP '%s' timed out after %ds", name, self._mcp_timeout)
            result_text = f"MCP tool '{name}' timed out after {self._mcp_timeout}s"
        except MCPConnectionError as exc:
            logger.warning("MCP '%s' connection error: %s", name, exc)
            result_text = f"MCP tool '{name}' unavailable: {exc}"
        except Exception:
            logger.exception("MCP '%s' unexpected error", name)
            result_text = f"MCP tool '{name}' internal error"

        # -- record in memory (success or failure) --
        self.memory.record_action(
            tick=tick,
            description=f"[MCP:{name}] {result_text[:200]}",
            location=loc,
        )

        # -- publish ToolResultEvent --
        if self._event_bus:
            try:
                await self._event_bus.publish(
                    ToolResultEvent(
                        agent_id=self._id, tool_name=name,
                        result=result_text[:512],
                    )
                )
            except Exception:
                logger.debug("publish ToolResultEvent failed", exc_info=True)

        return Speak(content=result_text[:2000], to="system")
