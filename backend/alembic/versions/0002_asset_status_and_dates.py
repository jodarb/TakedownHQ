"""asset status, status history and dates

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-08 11:20:00+00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STATUSES = ("detected", "confirmed", "requested", "taken_down", "rejected", "reactivated", "discarded")
# create_type=False: el tipo se crea una sola vez explícitamente y lo comparten varias columnas.
asset_status = postgresql.ENUM(*STATUSES, name="asset_status", create_type=False)


def upgrade() -> None:
    asset_status.create(op.get_bind(), checkfirst=True)

    op.add_column(
        "assets",
        sa.Column("status", asset_status, server_default="detected", nullable=False),
    )
    op.add_column(
        "assets",
        sa.Column(
            "status_changed_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.add_column("assets", sa.Column("detected_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "assets", sa.Column("whois_created_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_index(op.f("ix_assets_status"), "assets", ["status"], unique=False)

    op.create_table(
        "asset_status_changes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("asset_id", sa.Uuid(), nullable=False),
        sa.Column("from_status", asset_status, nullable=True),
        sa.Column("to_status", asset_status, nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "changed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_asset_status_changes_asset_id"), "asset_status_changes", ["asset_id"], unique=False
    )

    # Activos existentes: entrada inicial del historial con la fecha de alta.
    op.execute(
        """
        INSERT INTO asset_status_changes (id, asset_id, from_status, to_status, changed_at)
        SELECT gen_random_uuid(), id, NULL, status, created_at FROM assets
        """
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_asset_status_changes_asset_id"), table_name="asset_status_changes")
    op.drop_table("asset_status_changes")
    op.drop_index(op.f("ix_assets_status"), table_name="assets")
    op.drop_column("assets", "whois_created_at")
    op.drop_column("assets", "detected_at")
    op.drop_column("assets", "status_changed_at")
    op.drop_column("assets", "status")
    asset_status.drop(op.get_bind(), checkfirst=True)
