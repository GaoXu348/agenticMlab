"""init schema

Revision ID: 0001_init
Revises:
Create Date: 2026-04-01
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


revision = "0001_init"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "branches",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("parent_branch_id", sa.String(length=64), sa.ForeignKey("branches.id"), nullable=True),
        sa.Column("forked_from_event_id", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("note", sa.Text(), nullable=True),
        sa.UniqueConstraint(
            "parent_branch_id", "forked_from_event_id", "name",
            name="uq_branch_fork",
        ),
    )

    op.create_table(
        "events",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("branch_id", sa.String(length=64), sa.ForeignKey("branches.id"), nullable=False),
        sa.Column("seq", sa.BigInteger(), nullable=False),
        sa.Column("parent_event_id", sa.String(length=64), nullable=True),
        sa.Column("frame_id", sa.Integer(), nullable=False),
        sa.Column(
            "timestamp",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("intent", sa.Text(), nullable=False),
        sa.Column("actor", sa.Text(), nullable=True),
        sa.Column("payload", JSONB(), nullable=False),
        sa.Column("world_patch", JSONB(), nullable=True),
        sa.UniqueConstraint("branch_id", "seq", name="uq_event_seq"),
    )
    op.create_index("events_branch_frame", "events", ["branch_id", "frame_id"])

    op.create_table(
        "world_snapshots",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("branch_id", sa.String(length=64), sa.ForeignKey("branches.id"), nullable=False),
        sa.Column("at_event_id", sa.String(length=64), nullable=False),
        sa.Column("frame_id", sa.Integer(), nullable=False),
        sa.Column("world", JSONB(), nullable=False),
        sa.Column(
            "timestamp",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("world_snapshots_branch_frame", "world_snapshots", ["branch_id", "frame_id"])

    op.create_table(
        "agent_memory_snapshots",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("branch_id", sa.String(length=64), sa.ForeignKey("branches.id"), nullable=False),
        sa.Column("at_event_id", sa.String(length=64), nullable=False),
        sa.Column("agent_id", sa.Text(), nullable=False),
        sa.Column("messages", JSONB(), nullable=False),
        sa.Column("loop_state", JSONB(), nullable=True),
        sa.Column(
            "timestamp",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_table("agent_memory_snapshots")
    op.drop_index("world_snapshots_branch_frame", table_name="world_snapshots")
    op.drop_table("world_snapshots")
    op.drop_index("events_branch_frame", table_name="events")
    op.drop_table("events")
    op.drop_table("branches")
