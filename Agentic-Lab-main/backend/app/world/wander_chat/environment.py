"""Initial world for the walkable-mask free-roam chat demo."""
from __future__ import annotations

from app.engine.core.state import Agent, Position, TileCoord, WorldState

WANDER_TILE_SIZE = 16

WANDER_AGENTS = [
    ("alice",   "Alice",   TileCoord(46, 36)),
    ("bob",     "Bob",     TileCoord(117, 36)),
    ("charlie", "Charlie", TileCoord(52, 86)),
    ("diana",   "Diana",   TileCoord(119, 84)),
    ("eve",     "Eve",     TileCoord(88, 42)),
]


def initial_world() -> WorldState:
    agents: dict[str, Agent] = {}
    for aid, name, tile in WANDER_AGENTS:
        agents[aid] = Agent(
            id=aid,
            name=name,
            role="walker",
            status="idle",
            current_room_id="scitown",
            position=Position.from_tile(tile, WANDER_TILE_SIZE),
        )

    return WorldState(
        agents=agents,
        rooms={},
        tasks={},
        logs=[],
        tile_size=WANDER_TILE_SIZE,
    )
