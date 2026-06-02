"""Build the wander_chat runtime: five researchers roaming Scitown."""
from __future__ import annotations

from random import Random

from easyagent.core.schedule import AllParallel, MaxTicks
from easyagent.events.bus import EventBus
from easyagent.model.litellm_model import LiteLLMModel

from app.config import settings
from app.engine.agents.profile import AgentProfile
from app.engine.events.sink import EventSink
from app.engine.scheduling.tick_loop import TickLoop
from app.engine.world import SimWorld
from app.scenarios.wander_chat.entity import AutonomousWanderEntity
from app.world.wander_chat.observation import wander_observe_hook

AGENT_IDS = ["alice", "bob", "charlie", "diana", "eve"]


def build_runner(sink: EventSink, *, agent_profiles: dict[str, AgentProfile]) -> TickLoop:
    cfg = settings()
    model = LiteLLMModel(cfg.litellm_model)
    bus = EventBus()

    world = SimWorld(
        world_state=sink.world,
        sink=sink,
        hearing_range=6.0,
        max_ticks=150,
        observe_hook=wander_observe_hook,
    )

    entities: dict[str, AutonomousWanderEntity] = {}
    for i, aid in enumerate(AGENT_IDS):
        profile = agent_profiles[aid]
        entities[aid] = AutonomousWanderEntity(
            entity_id=aid,
            profile=profile,
            model=model,
            rng=Random(7 + i * 13),
            all_agent_ids=AGENT_IDS,
            profiles=agent_profiles,
            event_bus=bus,
        )

    schedule = MaxTicks(
        inner=AllParallel(ids=list(AGENT_IDS)),
        n=150,
    )

    loop = TickLoop(
        world=world,
        entities=entities,  # type: ignore[arg-type]
        schedule=schedule,
        bus=bus,
        tick_interval_ms=cfg.lab_tick_interval_ms,
        hearing_range=6.0,
    )

    return loop
