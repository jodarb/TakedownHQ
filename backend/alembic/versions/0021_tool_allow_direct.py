"""tool configs: explicit permission for automatic runs through the server IP (allow_direct)

Revision ID: 0021
Revises: 0020
Create Date: 2026-10-15 20:00:00+00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Sin permiso por defecto: las ejecuciones automáticas que tocan al objetivo sin VPS dejan de
    # lanzarse hasta que el usuario lo dé expresamente.
    op.add_column(
        "tool_configs",
        sa.Column("allow_direct", sa.Boolean(), server_default="false", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("tool_configs", "allow_direct")
