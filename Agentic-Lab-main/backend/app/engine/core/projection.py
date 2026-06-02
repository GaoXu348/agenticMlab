"""Pure projection: apply a domain event to a WorldState.

Validation lives here too. The ``apply_*`` helpers either return a populated
``world_patch`` describing what changed or raise ``IntentRejected`` if the
action is illegal.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any, Protocol

from .state import (
    LogEntry,
    Position,
    TileCoord,
    WorldState,
)
from app.engine.space.walkable import is_walkable_tile


class IntentRejected(Exception):
    """Tool call was structurally valid but illegal in current world state."""


@dataclass
class ApplyResult:
    """Outcome of applying a single intent.

    ``patch`` is the per-entity delta consumed by event publishing and replay.
    """
    patch: dict
    log: LogEntry | None = None


class IntentHandler(Protocol):
    def __call__(
        self,
        world: WorldState,
        actor: str,
        payload: dict[str, Any],
        *,
        timestamp: str,
        event_id: str,
    ) -> ApplyResult: ...


# ── intent handlers ───────────────────────────────────────────────────────────

def apply_move_to(
    world: WorldState,
    actor: str,
    payload: dict[str, Any],
    *,
    timestamp: str,
    event_id: str,
) -> ApplyResult:
    target = payload.get("target")
    if not isinstance(target, str):
        raise IntentRejected("move_to.target must be a string")

    agent = world.agents.get(actor)
    if agent is None:
        raise IntentRejected(f"unknown agent {actor}")

    # Resolve target → tile.
    if target.startswith("tile:"):
        try:
            xs, ys = target[5:].split(",")
            tile = TileCoord(int(xs), int(ys))
        except Exception as exc:  # noqa: BLE001
            raise IntentRejected(f"invalid tile: {target!r}") from exc
        if not is_walkable_tile(tile):
            raise IntentRejected(f"tile ({tile.x},{tile.y}) is not walkable")
        # Direct tile moves: reject if another agent already stands there so
        # two agents never occupy the same tile.
        if _is_tile_occupied_by_other(world, tile, exclude_actor=actor):
            raise IntentRejected(
                f"tile ({tile.x},{tile.y}) already occupied by another agent"
            )
        room_id = _room_id_for_tile(world, tile) or agent.current_room_id
    else:
        if target not in world.rooms:
            raise IntentRejected(f"unknown room {target!r}")
        # Room moves: pick a free tile inside the room (anchor first, then
        # closest unoccupied). This is what stops Alice and Bob from stacking.
        occupied = _occupied_tiles(world, exclude_actor=actor)
        tile = _pick_free_tile_in_room(world, target, occupied)
        room_id = target

    prev_room_id = agent.current_room_id
    path = _parse_movement_path(payload.get("path"), world, actor, tile)

    # Mutate.
    agent.position = Position.from_tile(tile, world.tile_size)
    agent.current_room_id = room_id
    agent.target_room_id = None
    agent.status = "idle"
    agent.is_moving = False

    # Sync room occupancy.
    if prev_room_id != room_id and prev_room_id in world.rooms:
        if actor in world.rooms[prev_room_id].agent_ids:
            world.rooms[prev_room_id].agent_ids.remove(actor)
    if room_id in world.rooms and actor not in world.rooms[room_id].agent_ids:
        world.rooms[room_id].agent_ids.append(actor)

    rooms_patch = []
    if prev_room_id != room_id:
        if prev_room_id in world.rooms:
            rooms_patch.append({
                "id": prev_room_id,
                "agentIds": list(world.rooms[prev_room_id].agent_ids),
                "status": _derive_room_status(world.rooms[prev_room_id].agent_ids, world),
            })
        if room_id in world.rooms:
            rooms_patch.append({
                "id": room_id,
                "agentIds": list(world.rooms[room_id].agent_ids),
                "status": _derive_room_status(world.rooms[room_id].agent_ids, world),
            })

    log: LogEntry | None = None
    if not payload.get("silent"):
        origin_desc = payload.get("origin_description", "")
        dest = f"({tile.x},{tile.y})"
        if origin_desc:
            msg = f"{agent.name} 从 {origin_desc} 移动到 {dest}"
        else:
            msg = f"{agent.name} 移动到 {dest}"
        log = LogEntry(
            id=f"log_{event_id}",
            time=timestamp,
            type="agent.moved",
            source_id=actor,
            message=msg,
        )

    agent_patch = {
        "id": actor,
        "status": "idle",
        "currentRoomId": room_id,
        "targetRoomId": None,
        "progress": 0.0,
        "position": agent.position.to_dict(),
        "isMoving": False,
    }
    if path:
        agent_patch["movement"] = {
            "kind": "path",
            "path": [Position.from_tile(step, world.tile_size).to_dict() for step in path],
            "durationMs": _movement_duration_ms(path),
        }

    patch = {
        "agents": [agent_patch],
        "rooms": rooms_patch,
    }
    return ApplyResult(patch=patch, log=log)


def _parse_movement_path(
    raw_path: Any,
    world: WorldState,
    actor: str,
    target: TileCoord,
) -> list[TileCoord]:
    if raw_path is None:
        return []
    if not isinstance(raw_path, list):
        raise IntentRejected("move_to.path must be a list")

    agent = world.agents.get(actor)
    if agent is None:
        raise IntentRejected(f"unknown agent {actor}")

    path: list[TileCoord] = []
    for raw in raw_path:
        if not isinstance(raw, dict):
            raise IntentRejected("move_to.path entries must be objects")
        x = raw.get("x")
        y = raw.get("y")
        if not isinstance(x, int) or not isinstance(y, int):
            raise IntentRejected("move_to.path entries require integer x/y")
        step = TileCoord(x, y)
        if not is_walkable_tile(step):
            raise IntentRejected(f"path tile ({step.x},{step.y}) is not walkable")
        path.append(step)

    if not path:
        return []
    if path[-1].x != target.x or path[-1].y != target.y:
        raise IntentRejected("move_to.path must end at move_to.target")

    prev = agent.position.tile
    for step in path:
        if abs(step.x - prev.x) + abs(step.y - prev.y) != 1:
            raise IntentRejected("move_to.path must be contiguous")
        prev = step
    return path


def _movement_duration_ms(path: list[TileCoord]) -> int:
    return max(180, min(1800, len(path) * 90))


# ── dispatch table ────────────────────────────────────────────────────────────

def base_intent_handlers() -> dict[str, IntentHandler]:
    return {"move_to": apply_move_to}


def apply_intent(
    world: WorldState,
    intent: str,
    actor: str,
    payload: dict[str, Any],
    *,
    timestamp: str,
    event_id: str,
    handlers: dict[str, IntentHandler] | None = None,
) -> ApplyResult:
    handler = (handlers or base_intent_handlers()).get(intent)
    if handler is None:
        raise IntentRejected(f"unknown intent {intent!r}")
    return handler(world, actor, payload, timestamp=timestamp, event_id=event_id)


# ── helpers ───────────────────────────────────────────────────────────────────

def clone_world(world: WorldState) -> WorldState:
    return copy.deepcopy(world)


def _room_id_for_tile(world: WorldState, tile: TileCoord) -> str | None:
    ts = world.tile_size
    px = tile.x * ts + ts // 2
    py = tile.y * ts + ts // 2
    for room in world.rooms.values():
        b = room.bounds
        if b.x <= px < b.x + b.width and b.y <= py < b.y + b.height:
            return room.id
    return None


def _pick_free_tile_in_room(
    world: WorldState,
    room_id: str,
    occupied: set[tuple[int, int]],
) -> TileCoord:
    room = world.rooms.get(room_id)
    if room is None:
        raise IntentRejected(f"unknown room {room_id!r}")

    ts = world.tile_size
    start_x = room.bounds.x // ts
    start_y = room.bounds.y // ts
    width = max(1, room.bounds.width // ts)
    height = max(1, room.bounds.height // ts)
    anchor = TileCoord(
        x=int(room.anchor.x // ts),
        y=int(room.anchor.y // ts),
    )
    candidates = [
        TileCoord(start_x + dx, start_y + dy)
        for dy in range(height)
        for dx in range(width)
    ]
    candidates.sort(
        key=lambda t: (abs(t.x - anchor.x) + abs(t.y - anchor.y), t.y, t.x)
    )
    for tile in candidates:
        if (tile.x, tile.y) not in occupied:
            return tile
    return candidates[0]


def _occupied_tiles(
    world: WorldState, *, exclude_actor: str | None = None
) -> set[tuple[int, int]]:
    out: set[tuple[int, int]] = set()
    for aid, agent in world.agents.items():
        if aid == exclude_actor:
            continue
        out.add((agent.position.tile.x, agent.position.tile.y))
    return out


def _is_tile_occupied_by_other(
    world: WorldState, tile: TileCoord, *, exclude_actor: str | None = None
) -> bool:
    return (tile.x, tile.y) in _occupied_tiles(world, exclude_actor=exclude_actor)


def _derive_room_status(agent_ids: list[str], world: WorldState) -> str:
    if not agent_ids:
        return "idle"
    statuses = [world.agents[aid].status for aid in agent_ids if aid in world.agents]
    if any(s == "error" for s in statuses):
        return "warning"
    if len(agent_ids) >= 2:
        return "busy"
    if any(s in ("working", "moving") for s in statuses):
        return "active"
    return "idle"
