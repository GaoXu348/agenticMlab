"""Build the demo_lab runtime: Alice, Bob, and Charlie."""
from __future__ import annotations

from typing import Any

from easyagent.core.schedule import AllParallel, MaxTicks, UntilPredicate
from easyagent.core.types import Action, LoopState
from easyagent.model.litellm_model import LiteLLMModel

from app.config import settings
from app.engine.agents.profile import AgentProfile
from app.engine.events.sink import EventSink
from app.engine.memory.agent_memory import AgentMemory
from app.engine.scheduling.tick_loop import TickLoop
from app.engine.world import SimWorld
from app.world.demo_lab.actions import Deliver, Pack, Pickup, Produce
from app.scenarios.demo_lab.entity import LabEntity
from app.world.demo_lab.observation import demo_lab_observe_hook
from app.scenarios.demo_lab.prompts import PROMPT_TEMPLATE
from app.scenarios.demo_lab.tools import build_tool_manager


def _handle_pickup(entity_id: str, action: Action, world: SimWorld) -> None:
    intent = "pickup_water" if action.item_type == "water" else "pickup_ore"  # type: ignore[union-attr]
    world.sink.submit(intent=intent, actor=entity_id, payload={})


def _handle_deliver(entity_id: str, action: Action, world: SimWorld) -> None:
    world.sink.submit(intent="deliver", actor=entity_id, payload={})


def _handle_pack(entity_id: str, action: Action, world: SimWorld) -> None:
    world.sink.submit(intent="pack", actor=entity_id, payload={})


def _handle_produce(entity_id: str, action: Action, world: SimWorld) -> None:
    world.sink.submit(intent="produce", actor=entity_id, payload={})


def build_runner(sink: EventSink, *, agent_profiles: dict[str, AgentProfile]) -> TickLoop:
    cfg = settings()
    model = LiteLLMModel(cfg.litellm_model)
    tool_manager = build_tool_manager()
    world_state = sink.world

    world = SimWorld(
        world_state=world_state,
        sink=sink,
        hearing_range=cfg.lab_hearing_range,
        max_ticks=cfg.lab_max_ticks_per_run,
        observe_hook=demo_lab_observe_hook,
        action_handlers={
            Pickup: _handle_pickup,
            Deliver: _handle_deliver,
            Pack: _handle_pack,
            Produce: _handle_produce,
        },
    )

    agent_defs = [
        ("alice", "Alice", "Bob 和 Charlie"),
        ("bob", "Bob", "Alice 和 Charlie"),
        ("charlie", "Charlie", "Alice 和 Bob"),
    ]

    entities: dict[str, LabEntity] = {}
    for eid, name, peers in agent_defs:
        profile = agent_profiles[eid]
        memory = AgentMemory(
            agent_id=eid,
            agent_name=name,
            model=model,
            memory_capacity=cfg.lab_memory_capacity,
            compression_threshold=cfg.lab_compression_threshold,
        )
        entities[eid] = LabEntity(
            entity_id=eid,
            name=name,
            model=model,
            system_prompt=PROMPT_TEMPLATE.format(
                self_name=name,
                peer_names=peers,
                personality=profile.personality,
            ),
            memory=memory,
            tool_manager=tool_manager,
        )

    def _factory_complete(state: LoopState) -> bool:
        factory = world_state.rooms.get("factory")
        if not factory:
            return False
        return int(factory.payload.get("products", 0)) >= int(factory.payload.get("capacity", 5))

    schedule = MaxTicks(
        inner=UntilPredicate(
            inner=AllParallel(ids=["alice", "bob", "charlie"]),
            predicate=_factory_complete,
        ),
        n=30,
    )

    return TickLoop(
        world=world,
        entities=entities,
        schedule=schedule,
        tick_interval_ms=cfg.lab_tick_interval_ms,
        hearing_range=cfg.lab_hearing_range,
    )
