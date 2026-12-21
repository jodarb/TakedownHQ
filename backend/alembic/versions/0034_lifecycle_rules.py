"""Reglas del ciclo de vida: los cambios de estado automáticos o sugeridos pasan a ser reglas que
crea el administrador (tabla lifecycle_rules) y la sugerencia se guarda en el activo.

Para no cambiar el comportamiento, se crean como reglas (editables y borrables) las dos que
estaban fijas en el código:
- «Posible caída»: Confirmado, Solicitado o Reactivado fuera de línea → Retirado; aplicar si
  «¿Sigue en línea?» tenía `auto_status` = 1, si no, sugerir.
- «Vuelve tras retirada»: Retirado en línea → Reactivado; aplicar.
Se quita el parámetro `auto_status` de «¿Sigue en línea?» y se guardan como sugerencia las que
antes se calculaban al leer el activo.

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-21 18:00:00.000000

"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_status = postgresql.ENUM(name="asset_status", create_type=False)


def upgrade() -> None:
    op.create_table(
        "lifecycle_rules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("from_statuses", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("to_status", _status, nullable=False),
        sa.Column("action", sa.String(length=10), nullable=False),
        sa.Column("match", sa.String(length=3), nullable=False),
        sa.Column("conditions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("previous", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("consecutive", sa.Integer(), nullable=False),
        sa.Column("min_days_in_status", sa.Integer(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.add_column("assets", sa.Column("status_suggestion", _status, nullable=True))
    op.add_column("assets", sa.Column("status_suggestion_reason", sa.Text(), nullable=True))
    op.add_column("assets", sa.Column("status_suggestion_rule_id", sa.Uuid(), nullable=True))
    op.add_column(
        "assets", sa.Column("status_suggestion_rule", sa.String(length=100), nullable=True)
    )
    op.add_column(
        "assets",
        sa.Column("status_suggestion_at", sa.DateTime(timezone=True), nullable=True),
    )

    conn = op.get_bind()
    auto = conn.execute(
        sa.text(
            "SELECT (settings->>'auto_status')::int FROM tool_configs WHERE tool_key = 'liveness'"
        )
    ).scalar()
    down_action = "apply" if auto == 1 else "suggest"
    rules = sa.table(
        "lifecycle_rules",
        sa.column("id", sa.Uuid()),
        sa.column("name", sa.String()),
        sa.column("enabled", sa.Boolean()),
        sa.column("position", sa.Integer()),
        sa.column("from_statuses", postgresql.JSONB()),
        sa.column("to_status", _status),
        sa.column("action", sa.String()),
        sa.column("match", sa.String()),
        sa.column("conditions", postgresql.JSONB()),
        sa.column("previous", postgresql.JSONB()),
        sa.column("consecutive", sa.Integer()),
        sa.column("min_days_in_status", sa.Integer()),
    )
    down_id, back_id = uuid.uuid4(), uuid.uuid4()
    op.bulk_insert(
        rules,
        [
            {
                "id": back_id,
                "name": "Vuelve tras retirada",
                "enabled": True,
                "position": 0,
                "from_statuses": ["taken_down"],
                "to_status": "reactivated",
                "action": "apply",
                "match": "all",
                "conditions": [{"signal": "liveness", "values": ["online"]}],
                "previous": [],
                "consecutive": 1,
                "min_days_in_status": None,
            },
            {
                "id": down_id,
                "name": "Posible caída",
                "enabled": True,
                "position": 1,
                "from_statuses": ["confirmed", "requested", "reactivated"],
                "to_status": "taken_down",
                "action": down_action,
                "match": "all",
                "conditions": [{"signal": "liveness", "values": ["offline"]}],
                "previous": [],
                "consecutive": 1,
                "min_days_in_status": None,
            },
        ],
    )
    if down_action == "suggest":
        conn.execute(
            sa.text(
                "UPDATE assets SET status_suggestion = 'taken_down', "
                "status_suggestion_reason = liveness_reason, status_suggestion_rule_id = :rule, "
                "status_suggestion_rule = 'Posible caída', "
                "status_suggestion_at = liveness_checked_at "
                "WHERE liveness_state = 'offline' "
                "AND status IN ('confirmed', 'requested', 'reactivated')"
            ),
            {"rule": down_id},
        )
    conn.execute(
        sa.text(
            "UPDATE tool_configs SET settings = settings - 'auto_status' "
            "WHERE tool_key = 'liveness'"
        )
    )


def downgrade() -> None:
    for column in (
        "status_suggestion_at",
        "status_suggestion_rule",
        "status_suggestion_rule_id",
        "status_suggestion_reason",
        "status_suggestion",
    ):
        op.drop_column("assets", column)
    op.drop_table("lifecycle_rules")
