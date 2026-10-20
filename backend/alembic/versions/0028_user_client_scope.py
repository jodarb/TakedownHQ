"""users: client visibility (all clients, a selection and unassigned assets)

Revision ID: 0028
Revises: 0027
Create Date: 2026-10-20 19:00:00+00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Los usuarios que ya existen siguen viéndolo todo.
    op.add_column(
        "users", sa.Column("all_clients", sa.Boolean(), server_default="true", nullable=False)
    )
    op.add_column(
        "users", sa.Column("see_unassigned", sa.Boolean(), server_default="false", nullable=False)
    )
    op.create_table(
        "user_clients",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "client_id"),
    )
    op.create_index("ix_user_clients_client_id", "user_clients", ["client_id"])


def downgrade() -> None:
    op.drop_index("ix_user_clients_client_id", table_name="user_clients")
    op.drop_table("user_clients")
    op.drop_column("users", "see_unassigned")
    op.drop_column("users", "all_clients")
