"""vps egress: single VPS connection and per-tool «use VPS» switch (replaces egress_connectors)

Revision ID: 0019
Revises: 0018
Create Date: 2026-10-09 18:00:00+00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # La salida anónima anterior (catálogo de conectores, Tor) se retira por completo.
    op.drop_index("uq_egress_connectors_single_active", table_name="egress_connectors")
    op.drop_table("egress_connectors")

    op.create_table(
        "vps_connection",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("protocol", sa.String(length=32), nullable=False),
        sa.Column("config", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.add_column(
        "tool_configs",
        sa.Column("use_vps", sa.Boolean(), server_default="false", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("tool_configs", "use_vps")
    op.drop_table("vps_connection")
    op.create_table(
        "egress_connectors",
        sa.Column("provider_key", sa.String(length=64), nullable=False),
        sa.Column(
            "config", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False
        ),
        sa.Column("is_active", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.PrimaryKeyConstraint("provider_key"),
    )
    op.create_index(
        "uq_egress_connectors_single_active",
        "egress_connectors",
        ["is_active"],
        unique=True,
        postgresql_where=sa.text("is_active"),
    )
