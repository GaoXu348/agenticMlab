"""Observation layer for wander_chat: WanderSlice + observe hook."""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from easyagent.core.types import PerceptionSlice

if TYPE_CHECKING:
    from app.engine.world import SimWorld


@dataclass(frozen=True)
class WanderSlice(PerceptionSlice):
    """Wander-chat-specific perception: who is nearby."""
    nearby_agents: tuple[dict[str, Any], ...] = ()


def wander_observe_hook(world: SimWorld, entity_id: str) -> tuple[PerceptionSlice, ...]:
    nearby = world.nearby_details(entity_id)
    return (WanderSlice(nearby_agents=tuple(nearby)),)
