"""Tool definitions for wander_chat using easyagent Tool protocol.

Includes social tools (say, set_intention, wait) and facility-bound
MCP-style tools (search_literature, goldschmidt_tolerance_factor, etc.).
"""
from __future__ import annotations

from typing import Any

from easyagent.tool.manager import ToolManager

from app.scenarios.wander_chat.facility_tool_registry import all_facility_tool_schemas


class SayTool:
    name = "say"
    type = "function"
    description = "对附近的人说一句话。可以和 set_intention 同时使用。"
    parameters = {
        "type": "object",
        "properties": {
            "content": {
                "type": "string",
                "description": "你想说的话（1-2句，自然简短）",
            },
        },
        "required": ["content"],
    }

    def init(self) -> None: pass
    def execute(self, **kwargs) -> str: return ""


class SetIntentionTool:
    """Dynamic tool whose schema depends on known agent names."""

    name = "set_intention"
    type = "function"
    description = (
        "设定你接下来的计划。系统会自动帮你寻路前往目标。"
        "如果你需要使用文献检索或钙钛矿计算工具，请用 go_to_facility 意图前往对应设施。"
    )

    def __init__(self, known_agents: list[str] | None = None) -> None:
        self._known_agents = known_agents or ["none"]
        self.parameters = {
            "type": "object",
            "properties": {
                "intention": {
                    "type": "string",
                    "enum": [
                        "go_find_someone",
                        "go_to_facility",
                        "explore_new_area",
                        "wander_around",
                        "stay_here",
                        "say_goodbye_and_leave",
                    ],
                    "description": (
                        "go_find_someone=去找某人聊天; "
                        "go_to_facility=前往设施使用工具(library=文献检索, compute_lab=计算工作站); "
                        "explore_new_area=去没去过的地方; "
                        "wander_around=随便走走; "
                        "stay_here=留在原地; "
                        "say_goodbye_and_leave=道别后离开"
                    ),
                },
                "target_agent": {
                    "type": "string",
                    "enum": self._known_agents,
                    "description": "go_find_someone 时指定要找的人",
                },
                "target_facility": {
                    "type": "string",
                    "enum": ["library", "compute_lab"],
                    "description": "go_to_facility 时指定目标设施",
                },
                "reason": {
                    "type": "string",
                    "description": "简短说明为什么（1句话）",
                },
            },
            "required": ["intention", "reason"],
        }

    def init(self) -> None: pass
    def execute(self, **kwargs) -> str: return ""


class WaitTool:
    name = "wait"
    type = "function"
    description = "原地等待一回合，什么也不做。"
    parameters = {"type": "object", "properties": {}}

    def init(self) -> None: pass
    def execute(self, **kwargs) -> str: return ""


def build_tool_schemas(known_agents: list[str]) -> list[dict[str, Any]]:
    """Build tool schemas for the wander_chat scenario.

    Includes social tools + facility-bound MCP-style tools.
    """
    tm = ToolManager(discover_builtin=False)
    tm.register(SayTool())
    tm.register(SetIntentionTool(known_agents))
    tm.register(WaitTool())
    schemas = tm.get_schema()
    # Append facility tool schemas so the LLM knows about available research tools
    schemas.extend(all_facility_tool_schemas())
    return schemas
