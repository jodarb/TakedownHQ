"""iocs and their sightings on assets

Revision ID: 0014
Revises: 0013
Create Date: 2026-10-09 00:30:00+00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "iocs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("type", sa.String(length=32), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("tlp", sa.String(length=8), nullable=False),
        sa.Column("confidence", sa.String(length=8), nullable=False),
        sa.Column(
            "tags", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("shareable", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "first_seen", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "last_seen", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("type", "value", name="uq_iocs_type_value"),
    )
    op.create_index(op.f("ix_iocs_type"), "iocs", ["type"])
    op.create_index(op.f("ix_iocs_value"), "iocs", ["value"])
    op.create_table(
        "ioc_sightings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("ioc_id", sa.Uuid(), nullable=False),
        sa.Column("asset_id", sa.Uuid(), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("tool_run_id", sa.Uuid(), nullable=True),
        sa.Column("context", sa.String(length=255), nullable=True),
        sa.Column(
            "first_seen", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "last_seen", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["ioc_id"], ["iocs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tool_run_id"], ["tool_runs.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ioc_id", "asset_id", name="uq_ioc_sightings_ioc_asset"),
    )
    op.create_index(op.f("ix_ioc_sightings_ioc_id"), "ioc_sightings", ["ioc_id"])
    op.create_index(op.f("ix_ioc_sightings_asset_id"), "ioc_sightings", ["asset_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_ioc_sightings_asset_id"), table_name="ioc_sightings")
    op.drop_index(op.f("ix_ioc_sightings_ioc_id"), table_name="ioc_sightings")
    op.drop_table("ioc_sightings")
    op.drop_index(op.f("ix_iocs_value"), table_name="iocs")
    op.drop_index(op.f("ix_iocs_type"), table_name="iocs")
    op.drop_table("iocs")
