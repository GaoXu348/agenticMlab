"""Intent and conversation state for wander_chat agents."""
from __future__ import annotations

from dataclasses import dataclass, field

from app.engine.core.state import TileCoord

GOODBYE_COOLDOWN_TICKS = 8


@dataclass
class AgentIntent:
    type: str  # "go_find_agent", "explore", "wander", "stay_and_chat"
    target_agent: str | None = None
    target_tile: TileCoord | None = None
    reason: str = ""
    path: list[TileCoord] = field(default_factory=list)
    started_tick: int = 0


@dataclass
class ConversationState:
    partners: set[str] = field(default_factory=set)
    my_turns: int = 0
    started_tick: int = 0


@dataclass
class WanderAgentState:
    intent: AgentIntent | None = None
    conversation: ConversationState | None = None
    visited_tiles: set[tuple[int, int]] = field(default_factory=set)
    last_known_positions: dict[str, TileCoord] = field(default_factory=dict)
    path_origin: TileCoord | None = None
    goodbye_cooldowns: dict[str, int] = field(default_factory=dict)
