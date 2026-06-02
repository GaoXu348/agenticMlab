"""A* pathfinding on the walkable tile grid."""
from __future__ import annotations

import heapq
from app.engine.core.state import TileCoord
from .walkable import walkable_tile_set


def astar(start: TileCoord, goal: TileCoord) -> list[TileCoord] | None:
    """Return shortest path from *start* to *goal* (exclusive of start).

    Returns ``None`` if no path exists.  The first element is the next
    step; the last element is the goal tile.
    """
    if start.x == goal.x and start.y == goal.y:
        return []

    allowed = walkable_tile_set()
    if (goal.x, goal.y) not in allowed:
        return None

    open_set: list[tuple[int, int, int, int]] = []  # (f, g, x, y)
    heapq.heappush(open_set, (0, 0, start.x, start.y))

    came_from: dict[tuple[int, int], tuple[int, int]] = {}
    g_score: dict[tuple[int, int], int] = {(start.x, start.y): 0}

    DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))

    while open_set:
        _, g, cx, cy = heapq.heappop(open_set)

        if cx == goal.x and cy == goal.y:
            path: list[TileCoord] = []
            cur = (cx, cy)
            while cur in came_from:
                path.append(TileCoord(cur[0], cur[1]))
                cur = came_from[cur]
            path.reverse()
            return path

        if g > g_score.get((cx, cy), float("inf")):
            continue

        for dx, dy in DIRS:
            nx, ny = cx + dx, cy + dy
            if (nx, ny) not in allowed:
                continue
            ng = g + 1
            if ng < g_score.get((nx, ny), float("inf")):
                g_score[(nx, ny)] = ng
                h = abs(nx - goal.x) + abs(ny - goal.y)
                heapq.heappush(open_set, (ng + h, ng, nx, ny))
                came_from[(nx, ny)] = (cx, cy)

    return None


def nearest_walkable_to(target: TileCoord, exclude: set[tuple[int, int]] | None = None) -> TileCoord | None:
    """Find the nearest walkable tile to *target* that is not in *exclude*."""
    allowed = walkable_tile_set()
    exclude = exclude or set()
    best: TileCoord | None = None
    best_dist = float("inf")
    for tx, ty in allowed:
        if (tx, ty) in exclude:
            continue
        d = abs(tx - target.x) + abs(ty - target.y)
        if d < best_dist:
            best_dist = d
            best = TileCoord(tx, ty)
    return best
