"""runs metadata

Revision ID: 0002_runs
Revises: 0001_init
Create Date: 2026-04-28
"""
from alembic import op
import sqlalchemy as sa


revision = "0002_runs"
down_revision = "0001_init"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("branches", sa.Column("label", sa.Text(), nullable=True))
    op.add_column("branches", sa.Column("world_id", sa.Text(), nullable=True))
    op.add_column("branches", sa.Column("strategy_id", sa.Text(), nullable=True))
    op.add_column("branches", sa.Column("status", sa.Text(), nullable=True))
    op.add_column(
        "branches",
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "branches",
        sa.Column("last_frame_id", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index(
        "branches_status_created_at",
        "branches",
        ["status", sa.text("created_at DESC")],
    )


def downgrade() -> None:
    op.drop_index("branches_status_created_at", table_name="branches")
    op.drop_column("branches", "last_frame_id")
    op.drop_column("branches", "finished_at")
    op.drop_column("branches", "status")
    op.drop_column("branches", "strategy_id")
    op.drop_column("branches", "world_id")
    op.drop_column("branches", "label")
