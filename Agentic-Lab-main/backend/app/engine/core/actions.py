"""Generic actions shared across scenarios."""
from __future__ import annotations

from dataclasses import dataclass

from easyagent.core.types import Action

from app.engine.core.state import TileCoord


@dataclass(frozen=True)
class MoveToRoom(Action):
    room_id: str = ""
    silent: bool = False
    origin_description: str = ""
    path: tuple[TileCoord, ...] = ()


@dataclass(frozen=True)
class EndTurn(Action):
    reason: str = ""


@dataclass(frozen=True)
class Wait(Action):
    pass
