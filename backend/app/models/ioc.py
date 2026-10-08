import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.asset import Asset


class IocType(str, enum.Enum):
    """Tipo de indicador. Se guarda como texto (no como enum de PostgreSQL) para poder añadir
    tipos sin migración."""

    DOMAIN = "domain"
    URL = "url"
    IP = "ip"
    EMAIL = "email"
    HASH_SHA256 = "hash_sha256"
    TELEGRAM_BOT = "telegram_bot"
    TELEGRAM_CHAT = "telegram_chat"
    WEBHOOK = "webhook"
    WALLET = "wallet"
    PHONE = "phone"
    OTHER = "other"


class Tlp(str, enum.Enum):
    """Traffic Light Protocol 2.0: hasta dónde se puede compartir."""

    CLEAR = "clear"
    GREEN = "green"
    AMBER = "amber"
    RED = "red"


class Confidence(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class Ioc(TimestampMixin, Base):
    """Indicador de compromiso. Un valor (normalizado) es un solo IOC aunque aparezca en varios
    activos: cada aparición es un avistamiento (IocSighting)."""

    __tablename__ = "iocs"
    __table_args__ = (UniqueConstraint("type", "value", name="uq_iocs_type_value"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    type: Mapped[str] = mapped_column(String(32), index=True)
    value: Mapped[str] = mapped_column(Text, index=True)
    tlp: Mapped[str] = mapped_column(String(8), default=Tlp.AMBER.value)
    confidence: Mapped[str] = mapped_column(String(8), default=Confidence.MEDIUM.value)
    tags: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    notes: Mapped[str | None] = mapped_column(Text, default=None)
    # Se puede exportar o enviar a plataformas de terceros (MISP, OpenCTI), según su TLP.
    shareable: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    first_seen: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_seen: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    sightings: Mapped[list["IocSighting"]] = relationship(
        back_populates="ioc", cascade="all, delete-orphan", order_by="IocSighting.last_seen.desc()"
    )


class IocSighting(Base):
    """Aparición de un IOC en un activo: de dónde sale (manual o herramienta) y en qué contexto."""

    __tablename__ = "ioc_sightings"
    __table_args__ = (UniqueConstraint("ioc_id", "asset_id", name="uq_ioc_sightings_ioc_asset"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    ioc_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("iocs.id", ondelete="CASCADE"), index=True)
    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assets.id", ondelete="CASCADE"), index=True
    )
    # «manual» o la clave de la herramienta que lo encontró.
    source: Mapped[str] = mapped_column(String(32), default="manual")
    tool_run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tool_runs.id", ondelete="SET NULL"), default=None
    )
    # Dónde se vio en el activo: «Hosting», «DNS · NS», «Web · URL final»…
    context: Mapped[str | None] = mapped_column(String(255), default=None)
    first_seen: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_seen: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    ioc: Mapped[Ioc] = relationship(back_populates="sightings")
    asset: Mapped["Asset"] = relationship()
