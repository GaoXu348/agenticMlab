"""Walkable tile helpers derived from the authored scitown Tiled map."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from random import Random

from app.engine.core.state import TileCoord


@lru_cache(maxsize=1)
def walkable_tiles() -> tuple[TileCoord, ...]:
    """Return walkable tiles in native 16px coordinates from the Tiled map."""
    map_path = (
        Path(__file__).resolve().parents[2]
        / "assets"
        / "maps"
        / "scitown.phaser.json"
    )
    data = json.loads(map_path.read_text(encoding="utf-8"))
    width = int(data["width"])
    height = int(data["height"])
    layer = next(l for l in data["layers"] if l["name"] == "walkableMask")
    mask: list[int] = layer["data"]

    out: list[TileCoord] = []
    for y in range(height):
        for x in range(width):
            if mask[y * width + x] > 0:
                out.append(TileCoord(x, y))
    return tuple(out)


@lru_cache(maxsize=1)
def walkable_tile_set() -> frozenset[tuple[int, int]]:
    return frozenset((t.x, t.y) for t in walkable_tiles())


def is_walkable_tile(tile: TileCoord) -> bool:
    return (tile.x, tile.y) in walkable_tile_set()


def random_walkable_tile(rng: Random) -> TileCoord:
    tiles = walkable_tiles()
    return tiles[rng.randrange(len(tiles))]


def walkable_neighbors(tile: TileCoord) -> list[TileCoord]:
    allowed = walkable_tile_set()
    candidates = [
        TileCoord(tile.x + 1, tile.y),
        TileCoord(tile.x - 1, tile.y),
        TileCoord(tile.x, tile.y + 1),
        TileCoord(tile.x, tile.y - 1),
    ]
    return [t for t in candidates if (t.x, t.y) in allowed]
