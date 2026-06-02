"""Tool definitions for demo_lab using easyagent Tool protocol."""
from __future__ import annotations

from easyagent.tool.manager import ToolManager


class MoveToTool:
    name = "move_to"
    type = "function"
    description = "Move to target room"
    parameters = {
        "type": "object",
        "properties": {
            "room_id": {"type": "string", "enum": ["home", "well", "mine", "storage", "factory"]},
        },
        "required": ["room_id"],
    }

    def init(self) -> None: pass
    def execute(self, **kwargs) -> str: return ""


class PickupTool:
    name = "pickup"
    type = "function"
    description = "Pick up a resource. Use 'water' at the well, 'ore' at the mine."
    parameters = {
        "type": "object",
        "properties": {
            "item_type": {"type": "string", "enum": ["water", "ore"]},
        },
        "required": ["item_type"],
    }

    def init(self) -> None: pass
    def execute(self, **kwargs) -> str: return ""


class DeliverTool:
    name = "deliver"
    type = "function"
    description = "Deliver what you're carrying to the current location (storage or factory)"
    parameters = {"type": "object", "properties": {}}

    def init(self) -> None: pass
    def execute(self, **kwargs) -> str: return ""


class PackTool:
    name = "pack"
    type = "function"
    description = "At the storage, pack 1 water + 1 ore into a part. You must not be carrying anything."
    parameters = {"type": "object", "properties": {}}

    def init(self) -> None: pass
    def execute(self, **kwargs) -> str: return ""


class ProduceTool:
    name = "produce"
    type = "function"
    description = "At the factory, consume 1 stored part to produce a product."
    parameters = {"type": "object", "properties": {}}

    def init(self) -> None: pass
    def execute(self, **kwargs) -> str: return ""


class SayTool:
    name = "say"
    type = "function"
    description = "Say something to nearby agents. You can also call another tool in the same turn."
    parameters = {
        "type": "object",
        "properties": {
            "content": {"type": "string"},
            "to": {"type": "string", "default": "*"},
        },
        "required": ["content"],
    }

    def init(self) -> None: pass
    def execute(self, **kwargs) -> str: return ""


class EndTurnTool:
    name = "end_turn"
    type = "function"
    description = "End your turn (task complete)"
    parameters = {
        "type": "object",
        "properties": {
            "reason": {"type": "string"},
        },
        "required": ["reason"],
    }

    def init(self) -> None: pass
    def execute(self, **kwargs) -> str: return ""


class WaitTool:
    name = "wait"
    type = "function"
    description = "Wait one tick, do nothing"
    parameters = {"type": "object", "properties": {}}

    def init(self) -> None: pass
    def execute(self, **kwargs) -> str: return ""


ALL_TOOLS = [
    MoveToTool, PickupTool, DeliverTool, PackTool,
    ProduceTool, SayTool, EndTurnTool, WaitTool,
]


def build_tool_manager() -> ToolManager:
    tm = ToolManager(discover_builtin=False)
    for cls in ALL_TOOLS:
        tm.register(cls())
    return tm
