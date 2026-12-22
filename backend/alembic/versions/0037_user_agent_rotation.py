"""Rotación de user agents en «Webs y capturas».

- `web_captures.user_agent`, `user_agents_checked` y `ua_variants`: user agent principal de la
  captura, los que se probaron y las visitas con otro user agent que vieron un contenido distinto.
- `app_settings.extra_user_agents`: user agents añadidos a los de por defecto.

Revision ID: 0037
Revises: 0036
Create Date: 2026-12-22 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0037"
down_revision: str | None = "0036"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("web_captures", sa.Column("user_agent", sa.String(length=100), nullable=True))
    op.add_column(
        "web_captures",
        sa.Column(
            "user_agents_checked",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
    )
    op.add_column(
        "web_captures",
        sa.Column(
            "ua_variants",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
    )
    op.add_column(
        "app_settings",
        sa.Column(
            "extra_user_agents",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("app_settings", "extra_user_agents")
    op.drop_column("web_captures", "ua_variants")
    op.drop_column("web_captures", "user_agents_checked")
    op.drop_column("web_captures", "user_agent")
