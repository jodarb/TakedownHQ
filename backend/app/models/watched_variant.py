"""Dominios parecidos (typosquatting) a los dominios oficiales de un cliente.

- `WatchedVariant`: cada variante generada de un dominio oficial y lo que se vio de ella en la
  última comprobación (si está registrada, si resuelve, si tiene MX…). Se guardan también las no
  registradas, para saber cuándo aparece una nueva.
- `VariantScan`: cada comprobación de las variantes de un cliente. Se lanza a mano desde la ficha
  del cliente y la hace el worker (`services/variant_service.py`).
"""

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class WatchedVariant(Base):
    __tablename__ = "watched_variants"
    __table_args__ = (UniqueConstraint("client_id", "variant", name="uq_watched_variant"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    client_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("clients.id", ondelete="CASCADE"), index=True
    )
    # Dominio oficial del que sale y técnica que la genera (tools/typosquat.FUZZERS).
    base_domain: Mapped[str] = mapped_column(String(253))
    variant: Mapped[str] = mapped_column(String(253))
    fuzzer: Mapped[str] = mapped_column(String(32))
    # Forma Unicode de una variante IDN (homoglifos), para mostrarla; nula si es ASCII.
    unicode: Mapped[str | None] = mapped_column(String(253), default=None)
    # Última comprobación: registrada (el DNS la conoce), con IPs, con MX y sus valores.
    registered: Mapped[bool] = mapped_column(Boolean, default=False)
    resolves: Mapped[bool] = mapped_column(Boolean, default=False)
    has_mx: Mapped[bool] = mapped_column(Boolean, default=False)
    ips: Mapped[list[str]] = mapped_column(JSONB, default=list)
    ns: Mapped[list[str]] = mapped_column(JSONB, default=list)
    mx: Mapped[list[str]] = mapped_column(JSONB, default=list)
    # RDAP (solo de las registradas): creación y registrador.
    whois_created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    registrar: Mapped[str | None] = mapped_column(String(255), default=None)
    # Alta en la vigilancia, cuándo se vio registrada por primera vez y última comprobación.
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    registered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    # Último cambio respecto a la comprobación anterior (se registra, deja de resolver, otras IPs…).
    changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    change_summary: Mapped[str | None] = mapped_column(Text, default=None)


class VariantScanStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"


class VariantScan(Base):
    __tablename__ = "variant_scans"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    client_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("clients.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(10), default=VariantScanStatus.PENDING.value)
    # Recuentos: variantes generadas y comprobadas, registradas, nuevas registradas y con cambios.
    summary: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
    error: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    actor_name: Mapped[str | None] = mapped_column(String(255), default=None)
