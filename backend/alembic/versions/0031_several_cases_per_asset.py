"""Varios casos por activo: número del caso dentro del activo.

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-21 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0031"
down_revision: str | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("takedown_cases_asset_id_key", "takedown_cases", type_="unique")
    # El caso que ya tuviera cada activo pasa a ser su caso 1.
    op.add_column(
        "takedown_cases",
        sa.Column("number", sa.Integer(), nullable=False, server_default="1"),
    )
    op.alter_column("takedown_cases", "number", server_default=None)
    op.create_unique_constraint(
        "takedown_cases_asset_id_number_key", "takedown_cases", ["asset_id", "number"]
    )
    op.create_index(
        op.f("ix_takedown_cases_asset_id"), "takedown_cases", ["asset_id"], unique=False
    )


def downgrade() -> None:
    # Solo es posible si ningún activo tiene más de un caso.
    op.drop_index(op.f("ix_takedown_cases_asset_id"), table_name="takedown_cases")
    op.drop_constraint("takedown_cases_asset_id_number_key", "takedown_cases", type_="unique")
    op.drop_column("takedown_cases", "number")
    op.create_unique_constraint("takedown_cases_asset_id_key", "takedown_cases", ["asset_id"])
