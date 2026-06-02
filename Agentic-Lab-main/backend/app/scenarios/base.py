"""ScenarioManifest: the self-contained definition of a simulation scenario."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from app.engine.agents.profile import AgentProfile


@dataclass(frozen=True)
class ScenarioManifest:
    id: str
    label: str
    world_factory: Callable[..., Any]
    runner_factory: Callable[..., Any]
    agent_profiles: dict[str, AgentProfile] = field(default_factory=dict)
    map_kind: str = "programmatic"
    intent_handlers: dict[str, Callable[..., Any]] = field(default_factory=dict)
    default_task: str | None = None
    carrying_colors: dict[str, str] = field(default_factory=dict)
