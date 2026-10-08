"""create timeline_events table and jobs.event_count

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-08 00:00:00+00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "jobs", sa.Column("event_count", sa.Integer(), server_default="0", nullable=False)
    )
    op.create_table(
        "timeline_events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "job_id", sa.Uuid(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("artifact", sa.Text(), nullable=False),
        sa.Column("size", sa.BigInteger(), nullable=True),
        sa.Column("sha256", sa.String(length=64), nullable=True),
    )
    op.create_index(
        "ix_timeline_events_job_id_timestamp", "timeline_events", ["job_id", "timestamp"]
    )


def downgrade() -> None:
    op.drop_index("ix_timeline_events_job_id_timestamp", table_name="timeline_events")
    op.drop_table("timeline_events")
    op.drop_column("jobs", "event_count")
