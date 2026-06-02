"""Demo lab world: 16x10 tiles + home/well/mine/storage/factory + agents."""
from __future__ import annotations

from dataclasses import dataclass

from app.engine.core.state import (
    Agent,
    Position,
    Room,
    RoomAnchor,
    RoomBounds,
    RoomType,
    TileCoord,
    WorldState,
    tile_to_pixel,
)

TILE_SIZE = 32

MAP_WIDTH_TILES = 16
MAP_HEIGHT_TILES = 10
MAP_PIXEL_WIDTH = MAP_WIDTH_TILES * TILE_SIZE
MAP_PIXEL_HEIGHT = MAP_HEIGHT_TILES * TILE_SIZE

FACTORY_CAPACITY = 5


@dataclass(frozen=True)
class RoomBlueprint:
    id: str
    name: str
    type: RoomType
    tile_x: int
    tile_y: int
    tile_w: int
    tile_h: int


ROOM_BLUEPRINTS: list[RoomBlueprint] = [
    RoomBlueprint("home",      "集合点",  "home",      1,  1, 3, 3),
    RoomBlueprint("well",      "井",      "well",      5,  1, 2, 2),
    RoomBlueprint("mine",      "矿场",    "mine",      5,  7, 2, 2),
    RoomBlueprint("storage",   "仓库",    "storage",   9,  2, 3, 3),
    RoomBlueprint("factory",   "加工处",  "factory",  13,  3, 3, 3),
]

ROOM_IDS: list[str] = [b.id for b in ROOM_BLUEPRINTS]


def _build_rooms() -> dict[str, Room]:
    rooms: dict[str, Room] = {}
    for b in ROOM_BLUEPRINTS:
        bounds = RoomBounds(
            x=b.tile_x * TILE_SIZE,
            y=b.tile_y * TILE_SIZE,
            width=b.tile_w * TILE_SIZE,
            height=b.tile_h * TILE_SIZE,
        )
        center = TileCoord(
            x=b.tile_x + b.tile_w // 2,
            y=b.tile_y + b.tile_h // 2,
        )
        anchor_pix = tile_to_pixel(center, TILE_SIZE)
        payload: dict = {}
        if b.id == "storage":
            payload = {
                "water_stored": 0,
                "ore_stored": 0,
            }
        elif b.id == "factory":
            payload = {
                "parts_stored": 0,
                "products": 0,
                "capacity": FACTORY_CAPACITY,
            }
        elif b.id == "well":
            payload = {"water_left": None}
        elif b.id == "mine":
            payload = {"ore_left": None}
        rooms[b.id] = Room(
            id=b.id,
            name=b.name,
            type=b.type,
            status="idle",
            agent_ids=[],
            bounds=bounds,
            anchor=RoomAnchor(x=anchor_pix.x, y=anchor_pix.y),
            payload=payload,
        )
    return rooms


def room_anchor_tile(room_id: str) -> TileCoord:
    for b in ROOM_BLUEPRINTS:
        if b.id == room_id:
            return TileCoord(
                x=b.tile_x + b.tile_w // 2,
                y=b.tile_y + b.tile_h // 2,
            )
    raise KeyError(room_id)


def room_tiles(room_id: str) -> list[TileCoord]:
    for b in ROOM_BLUEPRINTS:
        if b.id != room_id:
            continue
        anchor = TileCoord(
            x=b.tile_x + b.tile_w // 2,
            y=b.tile_y + b.tile_h // 2,
        )
        tiles: list[TileCoord] = []
        for dy in range(b.tile_h):
            for dx in range(b.tile_w):
                tiles.append(TileCoord(x=b.tile_x + dx, y=b.tile_y + dy))
        tiles.sort(
            key=lambda t: (abs(t.x - anchor.x) + abs(t.y - anchor.y), t.y, t.x)
        )
        return tiles
    raise KeyError(room_id)


def pick_free_tile_in_room(
    room_id: str,
    occupied: set[tuple[int, int]],
) -> TileCoord:
    candidates = room_tiles(room_id)
    for tile in candidates:
        if (tile.x, tile.y) not in occupied:
            return tile
    return candidates[0]


def initial_world() -> WorldState:
    rooms = _build_rooms()

    occupied: set[tuple[int, int]] = set()

    alice_tile = pick_free_tile_in_room("home", occupied)
    occupied.add((alice_tile.x, alice_tile.y))

    bob_tile = pick_free_tile_in_room("home", occupied)
    occupied.add((bob_tile.x, bob_tile.y))

    charlie_tile = pick_free_tile_in_room("home", occupied)
    occupied.add((charlie_tile.x, charlie_tile.y))

    alice = Agent(
        id="alice",
        name="Alice",
        role="worker",
        status="idle",
        current_room_id="home",
        position=Position.from_tile(alice_tile, TILE_SIZE),
    )
    bob = Agent(
        id="bob",
        name="Bob",
        role="worker",
        status="idle",
        current_room_id="home",
        position=Position.from_tile(bob_tile, TILE_SIZE),
    )
    charlie = Agent(
        id="charlie",
        name="Charlie",
        role="worker",
        status="idle",
        current_room_id="home",
        position=Position.from_tile(charlie_tile, TILE_SIZE),
    )
    rooms["home"].agent_ids = [alice.id, bob.id, charlie.id]

    return WorldState(
        agents={alice.id: alice, bob.id: bob, charlie.id: charlie},
        rooms=rooms,
        tasks={},
        logs=[],
        tile_size=TILE_SIZE,
    )
