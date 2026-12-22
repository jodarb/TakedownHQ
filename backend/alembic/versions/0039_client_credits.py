"""Clientes con créditos.

- `client_credits`: créditos de cada cliente (bolsa fija o renovación periódica).
- `assets.credit_exempt`: «No consume crédito», lo marca el analista.
- `app_settings.client_credits_enabled` (desactivado) y `app_settings.credit_defaults`.

Revision ID: 0039
Revises: 0038
Create Date: 2026-12-22 20:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0039"
down_revision: str | None = "0038"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "client_credits",
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("mode", sa.String(length=10), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("period", sa.String(length=10), nullable=True),
        sa.Column("carry_over", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("client_id"),
    )
    op.add_column(
        "assets",
        sa.Column("credit_exempt", sa.Boolean(), server_default="false", nullable=False),
    )
    op.add_column(
        "app_settings",
        sa.Column(
            "client_credits_enabled", sa.Boolean(), server_default="false", nullable=False
        ),
    )
    op.add_column(
        "app_settings",
        sa.Column("credit_defaults", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("app_settings", "credit_defaults")
    op.drop_column("app_settings", "client_credits_enabled")
    op.drop_column("assets", "credit_exempt")
    op.drop_table("client_credits")
