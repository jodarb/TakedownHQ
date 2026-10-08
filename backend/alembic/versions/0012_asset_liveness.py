"""asset liveness (tool «¿Sigue en línea?»)

Revision ID: 0012
Revises: 0011
Create Date: 2026-10-08 23:30:00+00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("assets", sa.Column("liveness_state", sa.String(length=10), nullable=True))
    op.add_column("assets", sa.Column("liveness_reason", sa.Text(), nullable=True))
    op.add_column(
        "assets", sa.Column("liveness_checked_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("assets", "liveness_checked_at")
    op.drop_column("assets", "liveness_reason")
    op.drop_column("assets", "liveness_state")
