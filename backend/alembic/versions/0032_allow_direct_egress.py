"""Configuración general: permitir salir por la IP del servidor (allow_direct_egress).

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-21 10:00:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "0032"
down_revision: str | None = "0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "app_settings",
        sa.Column("allow_direct_egress", sa.Boolean(), server_default="true", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("app_settings", "allow_direct_egress")
