"""Subscribe EasyAgent EventBus → EventSink.submit_log so messages,
tool calls, and tool results all show up as log-kind DomainEvents in the same
tick frame as the world events that they motivated.
"""
from __future__ import annotations

import logging

from easyagent.events.bus import EventBus
from easyagent.events.types import (
    MessageEvent,
    ToolCalledEvent,
    ToolResultEvent,
)

from app.engine.events.sink import EventSink

log = logging.getLogger(__name__)


def install(bus: EventBus, sink: EventSink) -> None:
    def _on_message(ev: MessageEvent) -> None:
        target = "*" if ev.is_broadcast else "&".join(sorted(list(ev.to)))
        sink.submit_log(
            intent="agent_message",
            actor=ev.sender,
            payload={"to": target, "content": ev.content[:512]},
            message=f"{ev.sender} → {target}: {ev.content[:120]}",
            log_type="agent.message",
        )

    def _on_tool_called(ev: ToolCalledEvent) -> None:
        sink.submit_log(
            intent="tool_called",
            actor=ev.agent_id,
            payload={"tool": ev.tool_name, "arguments": ev.arguments},
            message=f"{ev.agent_id} 调用工具 {ev.tool_name}",
            log_type="agent.tool_called",
        )

    def _on_tool_result(ev: ToolResultEvent) -> None:
        # Only surface meaningful results to keep the log readable.
        result = (ev.result or "").strip()
        if not result:
            return
        sink.submit_log(
            intent="tool_result",
            actor=ev.agent_id,
            payload={"tool": ev.tool_name, "result": result[:512]},
            message=f"{ev.agent_id}.{ev.tool_name} → {result[:80]}",
            log_type="agent.tool_result",
        )

    bus.subscribe(MessageEvent, _on_message)
    bus.subscribe(ToolCalledEvent, _on_tool_called)
    bus.subscribe(ToolResultEvent, _on_tool_result)
