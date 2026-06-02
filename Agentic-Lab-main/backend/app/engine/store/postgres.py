"""SQLAlchemy models + async EventLog repository on Postgres.

Schema mirrors the migration in alembic/versions/0001_init.py exactly.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any, AsyncIterator, cast

from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    delete,
    select,
    text,
    update,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.engine.events.model import DomainEvent


class Base(DeclarativeBase):
    pass


class BranchRow(Base):
    __tablename__ = "branches"
    id = Column(String(64), primary_key=True)
    name = Column(Text, nullable=False)
    parent_branch_id = Column(String(64), ForeignKey("branches.id"), nullable=True)
    forked_from_event_id = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    note = Column(Text, nullable=True)
    # Run metadata (added in 0002_runs).
    label = Column(Text, nullable=True)
    world_id = Column(Text, nullable=True)
    strategy_id = Column(Text, nullable=True)
    status = Column(Text, nullable=True)  # pending|running|paused|finished|failed|interrupted
    finished_at = Column(DateTime(timezone=True), nullable=True)
    last_frame_id = Column(Integer, nullable=False, default=0, server_default="0")
    __table_args__ = (
        UniqueConstraint("parent_branch_id", "forked_from_event_id", "name",
                         name="uq_branch_fork"),
        Index("branches_status_created_at", "status", "created_at"),
    )


class EventRow(Base):
    __tablename__ = "events"
    id = Column(String(64), primary_key=True)
    branch_id = Column(String(64), ForeignKey("branches.id"), nullable=False)
    seq = Column(BigInteger, nullable=False)
    parent_event_id = Column(String(64), nullable=True)
    frame_id = Column(Integer, nullable=False)
    timestamp = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    kind = Column(Text, nullable=False)
    intent = Column(Text, nullable=False)
    actor = Column(Text, nullable=True)
    payload = Column(JSONB, nullable=False)
    world_patch = Column(JSONB, nullable=True)
    __table_args__ = (
        UniqueConstraint("branch_id", "seq", name="uq_event_seq"),
        Index("events_branch_frame", "branch_id", "frame_id"),
    )


class WorldSnapshotRow(Base):
    __tablename__ = "world_snapshots"
    id = Column(String(64), primary_key=True)
    branch_id = Column(String(64), ForeignKey("branches.id"), nullable=False)
    at_event_id = Column(String(64), nullable=False)
    frame_id = Column(Integer, nullable=False)
    world = Column(JSONB, nullable=False)
    timestamp = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    __table_args__ = (
        Index("world_snapshots_branch_frame", "branch_id", "frame_id"),
    )


class AgentMemorySnapshotRow(Base):
    __tablename__ = "agent_memory_snapshots"
    id = Column(String(64), primary_key=True)
    branch_id = Column(String(64), ForeignKey("branches.id"), nullable=False)
    at_event_id = Column(String(64), nullable=False)
    agent_id = Column(Text, nullable=False)
    messages = Column(JSONB, nullable=False)
    loop_state = Column(JSONB, nullable=True)
    timestamp = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


# ── Repository ────────────────────────────────────────────────────────────────

class EventLog:
    def __init__(self, dsn: str) -> None:
        self._engine = create_async_engine(dsn, pool_pre_ping=True, pool_size=5)
        self._sessionmaker = async_sessionmaker(self._engine, expire_on_commit=False)

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        async with self._sessionmaker() as session:
            yield session

    async def ensure_branch(self, branch_id: str, name: str = "main") -> None:
        async with self._sessionmaker() as session, session.begin():
            existing = await session.get(BranchRow, branch_id)
            if existing is None:
                session.add(BranchRow(id=branch_id, name=name))

    async def insert_run_branch(
        self,
        *,
        branch_id: str,
        name: str,
        label: str | None,
        world_id: str,
        strategy_id: str,
        status: str = "running",
    ) -> None:
        """Create a fresh branch row for a new run.

        Differs from ``ensure_branch`` in that it always inserts (caller is
        responsible for the run_id being unique) and populates the run-tracking
        columns added in migration 0002_runs.
        """
        async with self._sessionmaker() as session, session.begin():
            session.add(BranchRow(
                id=branch_id,
                name=name,
                label=label,
                world_id=world_id,
                strategy_id=strategy_id,
                status=status,
            ))

    async def list_branches(self) -> list[dict[str, Any]]:
        async with self._sessionmaker() as session:
            stmt = select(BranchRow).order_by(BranchRow.created_at.desc())
            rows = (await session.execute(stmt)).scalars().all()
            return [_branch_row_to_dict(r) for r in rows]

    async def get_branch(self, branch_id: str) -> dict[str, Any] | None:
        async with self._sessionmaker() as session:
            row = await session.get(BranchRow, branch_id)
            if row is None:
                return None
            return _branch_row_to_dict(row)

    async def set_branch_status(
        self,
        branch_id: str,
        status: str,
        *,
        finished_at: Any = None,
        last_frame_id: int | None = None,
    ) -> None:
        async with self._sessionmaker() as session, session.begin():
            values: dict[str, Any] = {"status": status}
            if finished_at is not None:
                values["finished_at"] = finished_at
            if last_frame_id is not None:
                values["last_frame_id"] = last_frame_id
            await session.execute(
                update(BranchRow).where(BranchRow.id == branch_id).values(**values)
            )

    async def set_branch_label(self, branch_id: str, label: str | None) -> None:
        async with self._sessionmaker() as session, session.begin():
            await session.execute(
                update(BranchRow).where(BranchRow.id == branch_id).values(label=label)
            )

    async def mark_running_branches_interrupted_on_boot(self) -> int:
        """Sweep stale ``running`` / ``paused`` rows on startup. Returns count."""
        async with self._sessionmaker() as session, session.begin():
            res = await session.execute(
                update(BranchRow)
                .where(BranchRow.status.in_(("running", "paused")))
                .values(status="interrupted", finished_at=func.now())
            )
            return int(res.rowcount or 0)

    async def delete_branch_cascade(self, branch_id: str) -> None:
        """Delete all rows tied to ``branch_id`` in dependency order, then the
        branch row itself."""
        async with self._sessionmaker() as session, session.begin():
            await session.execute(
                delete(AgentMemorySnapshotRow).where(
                    AgentMemorySnapshotRow.branch_id == branch_id
                )
            )
            await session.execute(
                delete(WorldSnapshotRow).where(WorldSnapshotRow.branch_id == branch_id)
            )
            await session.execute(
                delete(EventRow).where(EventRow.branch_id == branch_id)
            )
            await session.execute(
                delete(BranchRow).where(BranchRow.id == branch_id)
            )

    async def truncate_all(self) -> None:
        """Wipe every run-related table. Used by LAB_WIPE_ON_BOOT."""
        async with self._sessionmaker() as session, session.begin():
            await session.execute(text(
                "TRUNCATE TABLE agent_memory_snapshots, world_snapshots, "
                "events, branches RESTART IDENTITY CASCADE"
            ))

    async def next_seq(self, branch_id: str) -> int:
        async with self._sessionmaker() as session:
            stmt = select(func.coalesce(func.max(EventRow.seq), 0)).where(
                EventRow.branch_id == branch_id
            )
            result = await session.execute(stmt)
            return int(result.scalar_one()) + 1

    async def append_events(self, events: list[DomainEvent]) -> None:
        if not events:
            return
        async with self._sessionmaker() as session, session.begin():
            session.add_all([
                EventRow(
                    id=e.id,
                    branch_id=e.branch_id,
                    seq=e.seq,
                    parent_event_id=e.parent_event_id,
                    frame_id=e.frame_id,
                    kind=e.kind,
                    intent=e.intent,
                    actor=e.actor,
                    payload=e.payload,
                    world_patch=e.world_patch,
                )
                for e in events
            ])

    async def write_world_snapshot(
        self,
        *,
        snapshot_id: str,
        branch_id: str,
        at_event_id: str,
        frame_id: int,
        world: dict[str, Any],
    ) -> None:
        async with self._sessionmaker() as session, session.begin():
            session.add(WorldSnapshotRow(
                id=snapshot_id,
                branch_id=branch_id,
                at_event_id=at_event_id,
                frame_id=frame_id,
                world=world,
            ))

    async def latest_world_snapshot(
        self, branch_id: str
    ) -> tuple[int, dict[str, Any]] | None:
        async with self._sessionmaker() as session:
            stmt = (
                select(WorldSnapshotRow.frame_id, WorldSnapshotRow.world)
                .where(WorldSnapshotRow.branch_id == branch_id)
                .order_by(WorldSnapshotRow.frame_id.desc())
                .limit(1)
            )
            row = (await session.execute(stmt)).first()
            if row is None:
                return None
            return int(row[0]), row[1]

    async def earliest_world_snapshot(
        self, branch_id: str
    ) -> tuple[int, dict[str, Any]] | None:
        async with self._sessionmaker() as session:
            stmt = (
                select(WorldSnapshotRow.frame_id, WorldSnapshotRow.world)
                .where(WorldSnapshotRow.branch_id == branch_id)
                .order_by(WorldSnapshotRow.frame_id.asc())
                .limit(1)
            )
            row = (await session.execute(stmt)).first()
            if row is None:
                return None
            return int(row[0]), row[1]

    async def events_in_range(
        self,
        branch_id: str,
        *,
        from_frame: int | None = None,
        to_frame: int | None = None,
        actor: str | None = None,
        limit: int = 1000,
    ) -> list[dict[str, Any]]:
        """Pull events for a branch with optional frame range / actor filter.

        ``from_frame`` is inclusive, ``to_frame`` inclusive. Result is in seq
        order so same-frame events keep their original interleaving.
        """
        async with self._sessionmaker() as session:
            stmt = (
                select(
                    EventRow.id,
                    EventRow.frame_id,
                    EventRow.seq,
                    EventRow.kind,
                    EventRow.intent,
                    EventRow.actor,
                    EventRow.payload,
                    EventRow.world_patch,
                    EventRow.timestamp,
                )
                .where(EventRow.branch_id == branch_id)
                .order_by(EventRow.seq.asc())
                .limit(limit)
            )
            if from_frame is not None:
                stmt = stmt.where(EventRow.frame_id >= from_frame)
            if to_frame is not None:
                stmt = stmt.where(EventRow.frame_id <= to_frame)
            if actor is not None:
                stmt = stmt.where(EventRow.actor == actor)
            rows = (await session.execute(stmt)).all()
            return [
                {
                    "id": r[0],
                    "frame_id": r[1],
                    "seq": r[2],
                    "kind": r[3],
                    "intent": r[4],
                    "actor": r[5],
                    "payload": r[6],
                    "world_patch": r[7],
                    "timestamp": r[8].isoformat() if r[8] else None,
                }
                for r in rows
            ]

    async def events_after_frame(
        self, branch_id: str, frame_id: int
    ) -> list[dict[str, Any]]:
        async with self._sessionmaker() as session:
            stmt = (
                select(
                    EventRow.id,
                    EventRow.frame_id,
                    EventRow.kind,
                    EventRow.intent,
                    EventRow.actor,
                    EventRow.payload,
                    EventRow.world_patch,
                    EventRow.timestamp,
                )
                .where(EventRow.branch_id == branch_id)
                .where(EventRow.frame_id > frame_id)
                .order_by(EventRow.seq.asc())
            )
            rows = (await session.execute(stmt)).all()
            return [
                {
                    "id": r[0],
                    "frame_id": r[1],
                    "kind": r[2],
                    "intent": r[3],
                    "actor": r[4],
                    "payload": r[5],
                    "world_patch": r[6],
                    "timestamp": r[7].isoformat() if r[7] else None,
                }
                for r in rows
            ]

    async def close(self) -> None:
        await self._engine.dispose()


def _branch_row_to_dict(r: BranchRow) -> dict[str, Any]:
    created_at = cast(datetime | None, r.created_at)
    finished_at = cast(datetime | None, r.finished_at)
    last_frame_id = cast(int | None, r.last_frame_id)
    return {
        "id": r.id,
        "name": r.name,
        "label": r.label,
        "world_id": r.world_id,
        "strategy_id": r.strategy_id,
        "status": r.status,
        "created_at": created_at.isoformat() if created_at is not None else None,
        "finished_at": finished_at.isoformat() if finished_at is not None else None,
        "last_frame_id": int(last_frame_id) if last_frame_id is not None else 0,
    }
