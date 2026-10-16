"""evidence: tool that stored it (Contenido descargable)

Revision ID: 0026
Revises: 0025
Create Date: 2026-10-16 16:00:00+00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Nulos = subidas por el analista (todas las que ya existían).
    op.add_column("evidence", sa.Column("tool_key", sa.String(length=64), nullable=True))
    op.add_column("evidence", sa.Column("tool_run_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "evidence_tool_run_id_fkey",
        "evidence",
        "tool_runs",
        ["tool_run_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("evidence_tool_run_id_fkey", "evidence", type_="foreignkey")
    op.drop_column("evidence", "tool_run_id")
    op.drop_column("evidence", "tool_key")
