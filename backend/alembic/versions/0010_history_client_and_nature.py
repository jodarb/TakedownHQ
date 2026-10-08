"""client and nature changes in the asset history

Revision ID: 0010
Revises: 0009
Create Date: 2026-10-08 22:00:00+00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "asset_status_changes",
        sa.Column("field", sa.String(length=20), server_default="status", nullable=False),
    )
    op.add_column("asset_status_changes", sa.Column("from_value", sa.Text(), nullable=True))
    op.add_column("asset_status_changes", sa.Column("to_value", sa.Text(), nullable=True))
    op.alter_column("asset_status_changes", "to_status", nullable=True)


def downgrade() -> None:
    op.execute("DELETE FROM asset_status_changes WHERE field <> 'status'")
    op.alter_column("asset_status_changes", "to_status", nullable=False)
    op.drop_column("asset_status_changes", "to_value")
    op.drop_column("asset_status_changes", "from_value")
    op.drop_column("asset_status_changes", "field")
