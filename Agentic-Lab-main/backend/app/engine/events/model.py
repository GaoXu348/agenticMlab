"""DomainEvent: the only persistent unit of meaning in the system."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

from ulid import ULID

EventKind = Literal["world", "log"]


def now_iso() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


def new_id() -> str:
    return str(ULID())


@dataclass
class DomainEvent:
    id: str
    branch_id: str
    seq: int
    parent_event_id: str | None
    frame_id: int
    timestamp: str
    kind: EventKind
    intent: str
    actor: str | None
    payload: dict[str, Any] = field(default_factory=dict)
    world_patch: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def make(
        cls,
        *,
        branch_id: str,
        seq: int,
        parent_event_id: str | None,
        frame_id: int,
        kind: EventKind,
        intent: str,
        actor: str | None,
        payload: dict[str, Any] | None = None,
        world_patch: dict[str, Any] | None = None,
    ) -> "DomainEvent":
        return cls(
            id=new_id(),
            branch_id=branch_id,
            seq=seq,
            parent_event_id=parent_event_id,
            frame_id=frame_id,
            timestamp=now_iso(),
            kind=kind,
            intent=intent,
            actor=actor,
            payload=payload or {},
            world_patch=world_patch,
        )
