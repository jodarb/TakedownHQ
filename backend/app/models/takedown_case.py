"""Casos de takedown (etapa 1 del plan en curso, docs/PLAN.md).

- **Caso** (`TakedownCase`): el seguimiento de la retirada de un activo. De momento, **uno por
  activo** (decisión del 2026-12-10): se cierra y se reabre, no se crea otro. Pasar a varios
  activos por caso será una tabla de relación nueva; nada de aquí lo impide.
- **Solicitud** (`TakedownRequest`): una petición de retirada a una vía (proveedor y canal). Guarda
  una copia de la vía tal como estaba, porque el motor de vías no guarda nada (se calcula al
  consultarse), y el texto que se envió.
- **Evento** (`TakedownRequestEvent`): la cronología de cada solicitud (alta, envío, respuesta,
  cambio de estado, nota), con su autor.

El envío es manual (decisión del 2026-12-10): la app no manda nada; el analista marca la solicitud
como enviada. Los estados se guardan como texto (no como enum de PostgreSQL) para poder añadir
valores sin migración.
"""

import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.asset import Asset


class CaseStatus(str, enum.Enum):
    OPEN = "open"
    CLOSED = "closed"


class RequestStatus(str, enum.Enum):
    """Ciclo de una solicitud. Los cambios son libres y quedan en sus eventos."""

    DRAFT = "draft"  # Preparada, sin enviar
    SENT = "sent"  # Enviada, sin respuesta
    ACKNOWLEDGED = "acknowledged"  # El proveedor acusa recibo o la está tramitando
    RESOLVED = "resolved"  # El proveedor dice haberlo retirado
    REJECTED = "rejected"  # El proveedor la deniega
    NO_RESPONSE = "no_response"  # Sin respuesta tras el plazo


# Estados que cuentan como «ya se ha pedido la retirada» (todos menos el borrador).
SUBMITTED_STATUSES = frozenset(RequestStatus) - {RequestStatus.DRAFT}


class RequestEventKind(str, enum.Enum):
    CREATED = "created"  # Alta de la solicitud
    STATUS = "status"  # Cambio de estado (incluido el envío: borrador → enviada)
    REPLY = "reply"  # Respuesta del proveedor
    NOTE = "note"  # Nota del analista


class TakedownCase(TimestampMixin, Base):
    __tablename__ = "takedown_cases"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Un caso por activo (único): se reabre en vez de crear otro.
    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assets.id", ondelete="CASCADE"), unique=True
    )
    status: Mapped[str] = mapped_column(String(8), default=CaseStatus.OPEN.value, index=True)
    notes: Mapped[str | None] = mapped_column(Text, default=None)
    close_reason: Mapped[str | None] = mapped_column(Text, default=None)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    # Quién lo abrió (y su nombre en ese momento).
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    actor_name: Mapped[str | None] = mapped_column(String(255), default=None)

    # Solo lectura (lista de casos); el activo no necesita conocer su caso.
    asset: Mapped["Asset"] = relationship(viewonly=True)
    requests: Mapped[list["TakedownRequest"]] = relationship(
        back_populates="case",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="TakedownRequest.created_at",
    )


class TakedownRequest(TimestampMixin, Base):
    __tablename__ = "takedown_requests"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    case_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("takedown_cases.id", ondelete="CASCADE"), index=True
    )
    # Proveedor del catálogo, si la vía lo tenía (nulo si no está en el catálogo o se borró).
    provider_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("providers.id", ondelete="SET NULL"), default=None, index=True
    )
    # Copia de la vía al crear la solicitud: tipo (registrar, hosting, platform…), nombre del
    # proveedor y motivo.
    route_kind: Mapped[str] = mapped_column(String(20))
    provider_name: Mapped[str | None] = mapped_column(String(255), default=None)
    route_reason: Mapped[str | None] = mapped_column(Text, default=None)
    channel_kind: Mapped[str] = mapped_column(String(8))
    channel_value: Mapped[str] = mapped_column(Text)
    subject: Mapped[str | None] = mapped_column(Text, default=None)
    body: Mapped[str | None] = mapped_column(Text, default=None)
    # Evidencias del activo adjuntas (ids). Si se borra una evidencia, su id se ignora al leer.
    evidence_ids: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    # Referencia o número de ticket que da el proveedor.
    reference: Mapped[str | None] = mapped_column(String(255), default=None)
    status: Mapped[str] = mapped_column(String(16), default=RequestStatus.DRAFT.value, index=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    # Último evento (alta, envío, respuesta, nota…): para los recordatorios de la etapa 1d.
    last_activity_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    actor_name: Mapped[str | None] = mapped_column(String(255), default=None)

    case: Mapped[TakedownCase] = relationship(back_populates="requests")
    events: Mapped[list["TakedownRequestEvent"]] = relationship(
        back_populates="request",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="TakedownRequestEvent.occurred_at.desc()",
    )


class TakedownRequestEvent(Base):
    __tablename__ = "takedown_request_events"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("takedown_requests.id", ondelete="CASCADE"), index=True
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

    request: Mapped[TakedownRequest] = relationship(back_populates="events")
