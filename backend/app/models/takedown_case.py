"""Casos de takedown (etapa 1 del plan en curso, docs/PLAN.md).

- **Caso** (`TakedownCase`): **una petición de retirada a una vía** (proveedor y canal) de un
  activo (decisión del 2026-12-21). Un activo tiene varios, abiertos a la vez si se pide a varias
  vías en paralelo, numerados dentro del activo (1, 2, 3…). Guarda una copia de la vía tal como
  estaba, porque el motor de vías no guarda nada (se calcula al consultarse), el texto que se
  envió, la referencia del proveedor y **un único estado** (decisión del 2026-12-21): pendiente de
  enviar, enviado, resuelto con éxito o resuelto sin éxito. Los dos primeros son «abiertos»; los
  resueltos, «cerrados».
- **Evento** (`TakedownCaseEvent`): la cronología del caso (alta, cambio de estado, respuesta del
  proveedor, nota), con su autor.
- **Evidencias** (`models/evidence.py`): cada una es de un caso (`Evidence.case_id`) o, si no,
  del activo (las que guardan las herramientas, hasta que se anexan a un caso). El correo enviado
  del caso es una de sus evidencias (`email_evidence_id`).

El envío es manual (decisión del 2026-12-10): la app no manda nada; el analista registra el caso
como enviado. Los estados se guardan como texto (no como enum de PostgreSQL) para poder añadir
valores sin migración.
"""

import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.asset import Asset


class CaseStatus(str, enum.Enum):
    """Estado del caso. Los cambios son libres y quedan en sus eventos."""

    PENDING = "pending"  # Pendiente de enviar
    SENT = "sent"  # Enviado
    SUCCEEDED = "succeeded"  # Resuelto con éxito
    FAILED = "failed"  # Resuelto sin éxito


# Abiertos: aún no resueltos. Los demás, cerrados (con `closed_at`).
OPEN_STATUSES = frozenset({CaseStatus.PENDING, CaseStatus.SENT})


class CaseEventKind(str, enum.Enum):
    CREATED = "created"  # Alta del caso
    STATUS = "status"  # Cambio de estado (incluido el envío: pendiente → enviado)
    REPLY = "reply"  # Respuesta del proveedor
    NOTE = "note"  # Nota del analista


class TakedownCase(TimestampMixin, Base):
    __tablename__ = "takedown_cases"
    __table_args__ = (UniqueConstraint("asset_id", "number"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assets.id", ondelete="CASCADE"), index=True
    )
    # Número del caso dentro del activo (1, 2, 3…), el que se ve en la UI. Nunca se reutiliza.
    number: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default=CaseStatus.PENDING.value, index=True)
    notes: Mapped[str | None] = mapped_column(Text, default=None)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Cuándo se resolvió (con o sin éxito); nulo mientras está abierto.
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)

    # Vía: proveedor del catálogo, si la vía lo tenía (nulo si no está en el catálogo o se
    # borró), y copia de la vía al abrir el caso: tipo (registrar, hosting, platform…), nombre del
    # proveedor y motivo. Nulos solo en casos antiguos sin solicitud (antes de la migración 0033).
    provider_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("providers.id", ondelete="SET NULL"), default=None, index=True
    )
    route_kind: Mapped[str | None] = mapped_column(String(20), default=None)
    provider_name: Mapped[str | None] = mapped_column(String(255), default=None)
    route_reason: Mapped[str | None] = mapped_column(Text, default=None)
    channel_kind: Mapped[str | None] = mapped_column(String(8), default=None)
    channel_value: Mapped[str | None] = mapped_column(Text, default=None)
    subject: Mapped[str | None] = mapped_column(Text, default=None)
    body: Mapped[str | None] = mapped_column(Text, default=None)
    # Referencia o número de ticket que da el proveedor.
    reference: Mapped[str | None] = mapped_column(String(255), default=None)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    # El correo enviado (.eml), guardado como evidencia del caso.
    email_evidence_id: Mapped[uuid.UUID | None] = mapped_column(
        # Nombre explícito: la clave es circular con evidence.case_id (`use_alter`).
        ForeignKey(
            "evidence.id",
            ondelete="SET NULL",
            use_alter=True,
            name="takedown_cases_email_evidence_id_fkey",
        ),
        default=None,
    )
    # Último evento (alta, envío, respuesta, nota…): orden de la lista y recordatorios (etapa 1d).
    last_activity_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Quién lo abrió (y su nombre en ese momento).
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    actor_name: Mapped[str | None] = mapped_column(String(255), default=None)

    # Solo lectura (lista de casos); el activo no necesita conocer sus casos.
    asset: Mapped["Asset"] = relationship(viewonly=True)
    events: Mapped[list["TakedownCaseEvent"]] = relationship(
        back_populates="case",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="TakedownCaseEvent.occurred_at.desc()",
    )


class TakedownCaseEvent(Base):
    __tablename__ = "takedown_case_events"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("takedown_cases.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(16))
    from_status: Mapped[str | None] = mapped_column(String(16), default=None)
    to_status: Mapped[str | None] = mapped_column(String(16), default=None)
    note: Mapped[str | None] = mapped_column(Text, default=None)
    # Cuándo ocurrió: por defecto, ahora; el analista puede fecharlo (una respuesta de ayer).
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    actor_name: Mapped[str | None] = mapped_column(String(255), default=None)

    case: Mapped[TakedownCase] = relationship(back_populates="events")
