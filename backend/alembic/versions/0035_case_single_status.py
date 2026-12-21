"""Un solo estado por caso: pendiente de enviar, enviado, resuelto con éxito o resuelto sin éxito.

Sustituye a abierto/cerrado (`status`) más el estado de la petición (`request_status`):
- borrador → pendiente; enviada, con acuse y sin respuesta → enviado; resuelta → resuelto con
  éxito; rechazada → resuelto sin éxito.
- Un caso cerrado que no estaba resuelto ni rechazado pasa a resuelto con éxito si el activo está
  retirado y, si no, a resuelto sin éxito. Uno resuelto o rechazado que seguía abierto queda
  resuelto (con `closed_at`).
- Los estados de la cronología se traducen igual. El motivo del cierre pasa a una nota de la
  cronología.

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-21 19:00:00.000000

"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0035"
down_revision: str | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_EVENT_MAP = {
    "draft": "pending",
    "sent": "sent",
    "acknowledged": "sent",
    "no_response": "sent",
    "resolved": "succeeded",
    "rejected": "failed",
}


def upgrade() -> None:
    conn = op.get_bind()
    op.alter_column("takedown_cases", "status", type_=sa.String(16))
    conn.execute(
        sa.text(
            """
            UPDATE takedown_cases c SET status = CASE
                WHEN c.request_status = 'resolved' THEN 'succeeded'
                WHEN c.request_status = 'rejected' THEN 'failed'
                WHEN c.status = 'closed' AND a.status = 'taken_down' THEN 'succeeded'
                WHEN c.status = 'closed' THEN 'failed'
                WHEN c.request_status = 'draft' THEN 'pending'
                ELSE 'sent'
            END,
            closed_at = CASE
                WHEN c.request_status IN ('resolved', 'rejected') OR c.status = 'closed'
                THEN coalesce(c.closed_at, c.last_activity_at)
                ELSE NULL
            END
            FROM assets a WHERE a.id = c.asset_id
            """
        )
    )
    for old, new in _EVENT_MAP.items():
        for column in ("from_status", "to_status"):
            conn.execute(
                sa.text(
                    f"UPDATE takedown_case_events SET {column} = :new WHERE {column} = :old"
                ),
                {"old": old, "new": new},
            )
    # Cambios que, con los estados nuevos, ya no son cambios (p. ej. enviada → con acuse).
    conn.execute(
        sa.text(
            "UPDATE takedown_case_events SET kind = 'note', from_status = NULL, to_status = NULL "
            "WHERE kind = 'status' AND from_status = to_status AND note IS NOT NULL"
        )
    )
    conn.execute(
        sa.text(
            "DELETE FROM takedown_case_events "
            "WHERE kind = 'status' AND from_status = to_status AND note IS NULL"
        )
    )
    for row in conn.execute(
        sa.text(
            "SELECT id, close_reason, coalesce(closed_at, last_activity_at) AS at "
            "FROM takedown_cases WHERE close_reason IS NOT NULL"
        )
    ):
        conn.execute(
            sa.text(
                "INSERT INTO takedown_case_events (id, case_id, kind, note, occurred_at) "
                "VALUES (:id, :case, 'note', :note, :at)"
            ),
            {
                "id": uuid.uuid4(),
                "case": row.id,
                "note": f"Motivo del cierre: {row.close_reason}",
                "at": row.at,
            },
        )
    op.drop_index(op.f("ix_takedown_cases_request_status"), table_name="takedown_cases")
    op.drop_column("takedown_cases", "request_status")
    op.drop_column("takedown_cases", "close_reason")


def downgrade() -> None:
    raise NotImplementedError("No se puede deshacer: restaura una copia de la BD.")
