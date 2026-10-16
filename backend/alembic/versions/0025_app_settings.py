"""app settings: general configuration (single row)

Revision ID: 0025
Revises: 0024
Create Date: 2026-10-16 10:00:00+00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Valores por defecto = los que estaban fijos en el código (30 días, 90 días, 50 MB, AMBER).
    op.create_table(
        "app_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("schedule_inactivity_days", sa.Integer(), server_default="30", nullable=False),
        sa.Column("recent_registration_days", sa.Integer(), server_default="90", nullable=False),
        sa.Column("evidence_max_mb", sa.Integer(), server_default="50", nullable=False),
        sa.Column("ioc_default_tlp", sa.String(length=8), server_default="amber", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("app_settings")
