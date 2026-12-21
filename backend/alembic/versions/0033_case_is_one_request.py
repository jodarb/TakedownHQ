"""Un caso = una petición a una vía: los datos de la solicitud pasan al caso, la cronología cuelga
del caso y cada evidencia puede ser de un caso.

Cada solicitud existente pasa a ser un caso: la primera de cada caso ocupa el propio caso y las
demás pasan a casos nuevos del mismo activo (con el mismo estado abierto/cerrado). Las evidencias
adjuntas a una solicitud pasan a ser de su caso, y el correo enviado («Correo enviado · …») queda
como el correo del caso. Los casos sin solicitudes se quedan sin vía.

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-21 16:00:00.000000

"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0033"
down_revision: str | None = "0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_REQUEST_FIELDS = (
    "provider_id",
    "route_kind",
    "provider_name",
    "route_reason",
    "channel_kind",
    "channel_value",
    "subject",
    "body",
    "reference",
    "sent_at",
    "last_activity_at",
)


def upgrade() -> None:
    op.add_column("takedown_cases", sa.Column("provider_id", sa.Uuid(), nullable=True))
    op.add_column("takedown_cases", sa.Column("route_kind", sa.String(20), nullable=True))
    op.add_column("takedown_cases", sa.Column("provider_name", sa.String(255), nullable=True))
    op.add_column("takedown_cases", sa.Column("route_reason", sa.Text(), nullable=True))
    op.add_column("takedown_cases", sa.Column("channel_kind", sa.String(8), nullable=True))
    op.add_column("takedown_cases", sa.Column("channel_value", sa.Text(), nullable=True))
    op.add_column("takedown_cases", sa.Column("subject", sa.Text(), nullable=True))
    op.add_column("takedown_cases", sa.Column("body", sa.Text(), nullable=True))
    op.add_column("takedown_cases", sa.Column("reference", sa.String(255), nullable=True))
    op.add_column(
        "takedown_cases",
        sa.Column("request_status", sa.String(16), server_default="draft", nullable=False),
    )
    op.alter_column("takedown_cases", "request_status", server_default=None)
    op.add_column(
        "takedown_cases", sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("takedown_cases", sa.Column("email_evidence_id", sa.Uuid(), nullable=True))
    op.add_column(
        "takedown_cases",
        sa.Column(
            "last_activity_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_foreign_key(
        "takedown_cases_provider_id_fkey",
        "takedown_cases",
        "providers",
        ["provider_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "takedown_cases_email_evidence_id_fkey",
        "takedown_cases",
        "evidence",
        ["email_evidence_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(op.f("ix_takedown_cases_provider_id"), "takedown_cases", ["provider_id"])
    op.create_index(
        op.f("ix_takedown_cases_request_status"), "takedown_cases", ["request_status"]
    )

    op.add_column("evidence", sa.Column("case_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "evidence_case_id_fkey",
        "evidence",
        "takedown_cases",
        ["case_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(op.f("ix_evidence_case_id"), "evidence", ["case_id"])

    op.create_table(
        "takedown_case_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("from_status", sa.String(16), nullable=True),
        sa.Column("to_status", sa.String(16), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("actor_name", sa.String(255), nullable=True),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["case_id"], ["takedown_cases.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_takedown_case_events_case_id"), "takedown_case_events", ["case_id"]
    )

    _move_requests_to_cases(op.get_bind())

    op.drop_table("takedown_request_events")
    op.drop_table("takedown_requests")


def _move_requests_to_cases(conn: sa.Connection) -> None:
    cases = conn.execute(
        sa.text(
            "SELECT id, asset_id, status, close_reason, closed_at, opened_at "
            "FROM takedown_cases ORDER BY asset_id, number"
        )
    ).mappings().all()
    next_number: dict[uuid.UUID, int] = {
        row.asset_id: row.n
        for row in conn.execute(
            sa.text("SELECT asset_id, max(number) AS n FROM takedown_cases GROUP BY asset_id")
        )
    }
    for case in cases:
        requests = conn.execute(
            sa.text("SELECT * FROM takedown_requests WHERE case_id = :c ORDER BY created_at"),
            {"c": case["id"]},
        ).mappings().all()
        if not requests:
            conn.execute(
                sa.text("UPDATE takedown_cases SET last_activity_at = opened_at WHERE id = :c"),
                {"c": case["id"]},
            )
            continue
        for i, req in enumerate(requests):
            values = {f: req[f] for f in _REQUEST_FIELDS}
            values["request_status"] = req["status"]
            if i == 0:
                target = case["id"]
                sets = ", ".join(f"{k} = :{k}" for k in values)
                conn.execute(
                    sa.text(f"UPDATE takedown_cases SET {sets} WHERE id = :target"),
                    {**values, "target": target},
                )
            else:
                target = uuid.uuid4()
                next_number[case["asset_id"]] += 1
                row = {
                    **values,
                    "id": target,
                    "asset_id": case["asset_id"],
                    "number": next_number[case["asset_id"]],
                    "status": case["status"],
                    "close_reason": case["close_reason"],
                    "closed_at": case["closed_at"],
                    "opened_at": req["created_at"],
                    "actor_id": req["actor_id"],
                    "actor_name": req["actor_name"],
                }
                cols = ", ".join(row)
                params = ", ".join(f":{k}" for k in row)
                conn.execute(
                    sa.text(
                        f"INSERT INTO takedown_cases ({cols}, created_at, updated_at) "
                        f"VALUES ({params}, now(), now())"
                    ),
                    row,
                )
            conn.execute(
                sa.text(
                    "INSERT INTO takedown_case_events (id, case_id, kind, from_status, "
                    "to_status, note, occurred_at, actor_id, actor_name) "
                    "SELECT id, :target, kind, from_status, to_status, note, occurred_at, "
                    "actor_id, actor_name FROM takedown_request_events WHERE request_id = :r"
                ),
                {"target": target, "r": req["id"]},
            )
            evidence_ids = [uuid.UUID(e) for e in (req["evidence_ids"] or [])]
            if evidence_ids:
                conn.execute(
                    sa.text(
                        "UPDATE evidence SET case_id = :target "
                        "WHERE id = ANY(:ids) AND case_id IS NULL"
                    ),
                    {"target": target, "ids": evidence_ids},
                )
                email = conn.scalar(
                    sa.text(
                        "SELECT id FROM evidence WHERE id = ANY(:ids) "
                        "AND title LIKE 'Correo enviado%' ORDER BY uploaded_at DESC LIMIT 1"
                    ),
                    {"ids": evidence_ids},
                )
                if email is not None:
                    conn.execute(
                        sa.text("UPDATE takedown_cases SET email_evidence_id = :e WHERE id = :c"),
                        {"e": email, "c": target},
                    )


def downgrade() -> None:
    raise NotImplementedError(
        "No se puede deshacer: las solicitudes ya son casos. Restaura una copia de la BD."
    )
