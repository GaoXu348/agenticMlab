"""Canonical simulation state shared by runtime, scenarios, and event replay."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

# ── Status enums ──────────────────────────────────────────────────────────────

AgentStatus = Literal["idle", "moving", "working", "waiting", "error", "offline"]
AgentRole = Literal["worker"]
RoomType = str
RoomStatus = Literal["idle", "active", "busy", "warning", "offline"]
TaskStatus = Literal["pending", "running", "done", "failed"]
Carrying = str | None

@dataclass
class TileCoord:
    x: int
    y: int

    def to_dict(self) -> dict:
        return {"x": self.x, "y": self.y}


@dataclass
class PixelCoord:
    x: float
    y: float

    def to_dict(self) -> dict:
        return {"x": self.x, "y": self.y}


def tile_to_pixel(tile: TileCoord, tile_size: int) -> PixelCoord:
    """Pixel of the tile center."""
    return PixelCoord(
        x=tile.x * tile_size + tile_size / 2,
        y=tile.y * tile_size + tile_size / 2,
    )


# ── Entities ──────────────────────────────────────────────────────────────────

@dataclass
class Position:
    tile: TileCoord
    pixel: PixelCoord

    def to_dict(self) -> dict:
        return {"tile": self.tile.to_dict(), "pixel": self.pixel.to_dict()}

    @classmethod
    def from_tile(cls, tile: TileCoord, tile_size: int) -> "Position":
        return cls(tile=tile, pixel=tile_to_pixel(tile, tile_size))


@dataclass
class Agent:
    id: str
    name: str
    role: str
    status: AgentStatus
    current_room_id: str
    progress: float = 0.0
    target_room_id: str | None = None
    current_task_id: str | None = None
    position: Position = field(default_factory=lambda: Position(
        tile=TileCoord(0, 0), pixel=PixelCoord(0, 0),
    ))
    target_position: Position | None = None
    is_moving: bool = False
    carrying: Carrying = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "role": self.role,
            "status": self.status,
            "currentRoomId": self.current_room_id,
            "progress": self.progress,
            "targetRoomId": self.target_room_id,
            "currentTaskId": self.current_task_id,
            "position": self.position.to_dict(),
            "targetPosition": self.target_position.to_dict() if self.target_position else None,
            "isMoving": self.is_moving,
            "carrying": self.carrying,
        }


@dataclass
class RoomBounds:
    x: int
    y: int
    width: int
    height: int

    def to_dict(self) -> dict:
        return {"x": self.x, "y": self.y, "width": self.width, "height": self.height}


@dataclass
class RoomAnchor:
    x: float
    y: float

    def to_dict(self) -> dict:
        return {"x": self.x, "y": self.y}


@dataclass
class Room:
    id: str
    name: str
    type: RoomType
    status: RoomStatus
    agent_ids: list[str] = field(default_factory=list)
    bounds: RoomBounds = field(default_factory=lambda: RoomBounds(0, 0, 0, 0))
    anchor: RoomAnchor = field(default_factory=lambda: RoomAnchor(0, 0))
    payload: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        d = {
            "id": self.id,
            "name": self.name,
            "type": self.type,
            "status": self.status,
            "agentIds": list(self.agent_ids),
            "bounds": self.bounds.to_dict(),
            "anchor": self.anchor.to_dict(),
        }
        if self.payload:
            d["payload"] = self.payload
        return d


@dataclass
class Task:
    id: str
    title: str
    type: str
    status: TaskStatus
    progress: float = 0.0
    owner_agent_id: str | None = None
    room_id: str | None = None
    started_at: str | None = None
    finished_at: str | None = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "type": self.type,
            "status": self.status,
            "progress": self.progress,
            "ownerAgentId": self.owner_agent_id,
            "roomId": self.room_id,
            "startedAt": self.started_at,
            "finishedAt": self.finished_at,
        }


@dataclass
class LogEntry:
    id: str
    time: str
    type: str
    message: str
    source_id: str | None = None
    hearable_by: list[str] | None = None

    def to_dict(self) -> dict:
        d = {
            "id": self.id,
            "time": self.time,
            "type": self.type,
            "sourceId": self.source_id,
            "message": self.message,
        }
        if self.hearable_by is not None:
            d["hearableBy"] = self.hearable_by
        return d


@dataclass
class WorldState:
    agents: dict[str, Agent] = field(default_factory=dict)
    rooms: dict[str, Room] = field(default_factory=dict)
    tasks: dict[str, Task] = field(default_factory=dict)
    logs: list[LogEntry] = field(default_factory=list)
    tile_size: int = 32

    def to_dict(self) -> dict:
        return {
            "agents": {aid: a.to_dict() for aid, a in self.agents.items()},
            "rooms": {rid: r.to_dict() for rid, r in self.rooms.items()},
            "tasks": {tid: t.to_dict() for tid, t in self.tasks.items()},
            "logs": [log.to_dict() for log in self.logs],
        }
