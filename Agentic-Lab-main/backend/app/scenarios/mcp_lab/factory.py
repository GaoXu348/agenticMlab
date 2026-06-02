"""Build the mcp_lab runtime: single MCP-enabled assistant entity.

Step 1 skeleton — reuses demo_lab world, creates EventBus, wires entity.
"""
from __future__ import annotations

from easyagent.core.schedule import AllParallel, MaxTicks
from easyagent.events.bus import EventBus
from easyagent.model.litellm_model import LiteLLMModel
from easyagent.tool.manager import ToolManager

from app.config import settings
from app.engine.agents.profile import AgentProfile
from app.engine.events.sink import EventSink
from app.engine.memory.agent_memory import AgentMemory
from app.engine.scheduling.tick_loop import TickLoop
from app.engine.world import SimWorld
from app.world.demo_lab.observation import demo_lab_observe_hook
from app.scenarios.mcp_lab.entity import MCPLabEntity
from app.scenarios.mcp_lab.prompts import MCP_SYSTEM_PROMPT


def build_runner(sink: EventSink, *, agent_profiles: dict[str, AgentProfile]) -> TickLoop:
    cfg = settings()
    model = LiteLLMModel(cfg.litellm_model)
    tool_manager = ToolManager(discover_builtin=False)  # MCP tools populated lazily
    bus = EventBus()  # shared between entity and TickLoop; bridge installed by RunManager

    world = SimWorld(
        world_state=sink.world,
        sink=sink,
        hearing_range=cfg.lab_hearing_range,
        max_ticks=cfg.lab_max_ticks_per_run,
        observe_hook=demo_lab_observe_hook,
    )

    memory = AgentMemory(
        agent_id="assistant",
        agent_name="MCP Assistant",
        model=model,
        memory_capacity=cfg.lab_memory_capacity,
        compression_threshold=cfg.lab_compression_threshold,
    )

    entity = MCPLabEntity(
        entity_id="assistant",
        name="MCP Assistant",
        model=model,
        system_prompt=MCP_SYSTEM_PROMPT,
        memory=memory,
        tool_manager=tool_manager,
        event_bus=bus,
    )

    schedule = MaxTicks(inner=AllParallel(ids=["assistant"]), n=30)

    return TickLoop(
        world=world,
        entities={"assistant": entity},
        schedule=schedule,
        bus=bus,
        tick_interval_ms=cfg.lab_tick_interval_ms,
        hearing_range=cfg.lab_hearing_range,
    )
