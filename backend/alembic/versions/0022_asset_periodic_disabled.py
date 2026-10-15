"""assets: per-asset switch to disable periodic tool runs (periodic_disabled)

Revision ID: 0022
Revises: 0021
Create Date: 2026-10-15 21:00:00+00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "assets",
        sa.Column("periodic_disabled", sa.Boolean(), server_default="false", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("assets", "periodic_disabled")
