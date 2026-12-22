"""Herramientas: rotación de user agents configurable (todos o solo el principal).

- `tool_configs.ua_rotation`: en las herramientas que visitan al objetivo con los user agents de la
  rotación (Webs y capturas, ¿Sigue en línea?, captura de rutas), si las ejecuciones automáticas
  (y por defecto las manuales) usan todos o solo el principal. Activada por defecto.

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-22 20:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0038"
down_revision: str | None = "0037"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tool_configs",
        sa.Column("ua_rotation", sa.Boolean(), server_default="true", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("tool_configs", "ua_rotation")
