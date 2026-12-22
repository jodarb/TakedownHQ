"""Activo: fechas de solicitud y retirada y ticket. Configuración: columnas de la lista de activos.

- `assets.requested_at`: a mano o, si está vacía, al abrir el primer caso. Se rellena con la
  fecha del primer caso de cada activo que ya tenga casos.
- `assets.ticket`: texto libre.
- `assets.taken_down_at`: a mano o, si está vacía, al pasar a «Retirado». Se rellena con el primer
  paso a «Retirado» del historial de cada activo.
- `app_settings.asset_list_columns`: columnas de la lista de activos, en orden (todas por
  defecto).

Revision ID: 0036
Revises: 0035
Create Date: 2026-12-22 10:00:00.000000

"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0036"
down_revision: str | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Copia de app.models.app_settings.DEFAULT_ASSET_LIST_COLUMNS en el momento de esta migración.
_DEFAULT_COLUMNS = [
    "number",
    "periodic",
    "type",
    "value",
    "status",
    "alert",
    "liveness",
    "platform",
    "client",
    "ticket",
    "detected_at",
    "requested_at",
    "taken_down_at",
    "whois_created_at",
    "created_at",
]


def upgrade() -> None:
    op.add_column("assets", sa.Column("requested_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("assets", sa.Column("ticket", sa.Text(), nullable=True))
    op.add_column("assets", sa.Column("taken_down_at", sa.DateTime(timezone=True), nullable=True))
    op.execute(
        """
        UPDATE assets a SET requested_at = c.first
        FROM (SELECT asset_id, min(created_at) AS first FROM takedown_cases GROUP BY asset_id) c
        WHERE c.asset_id = a.id
        """
    )
    op.execute(
        """
        UPDATE assets a SET taken_down_at = h.first
        FROM (
            SELECT asset_id, min(changed_at) AS first FROM asset_status_changes
            WHERE to_status = 'taken_down' GROUP BY asset_id
        ) h
        WHERE h.asset_id = a.id
        """
    )
    op.add_column(
        "app_settings",
        sa.Column(
            "asset_list_columns",
            postgresql.JSONB(),
            server_default=sa.text(f"'{json.dumps(_DEFAULT_COLUMNS)}'::jsonb"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("app_settings", "asset_list_columns")
    op.drop_column("assets", "taken_down_at")
    op.drop_column("assets", "ticket")
    op.drop_column("assets", "requested_at")
