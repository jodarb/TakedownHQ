import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.client import Client

if TYPE_CHECKING:
    from app.models.asset_status_change import AssetStatusChange


class AssetType(str, enum.Enum):
    DOMAIN = "domain"
    URL = "url"
    IP = "ip"
    SOCIAL_PROFILE = "social_profile"
    SOCIAL_POST = "social_post"
    MOBILE_APP = "mobile_app"
    EMAIL = "email"
    PHONE = "phone"
    MARKETPLACE_LISTING = "marketplace_listing"
    OTHER = "other"


class AssetStatus(str, enum.Enum):
    """Ciclo de vida del activo. Los cambios son libres y quedan en AssetStatusChange."""

    DETECTED = "detected"  # Registrado, pendiente de revisar
    CONFIRMED = "confirmed"  # Verificado como malicioso, listo para solicitar la retirada
    REQUESTED = "requested"  # Solicitud de takedown enviada
    TAKEN_DOWN = "taken_down"  # Ya no está accesible
    REJECTED = "rejected"  # El proveedor deniega o no responde
    REACTIVATED = "reactivated"  # Estaba retirado y vuelve a estar en línea
    DISCARDED = "discarded"  # Falso positivo o fuera de alcance


asset_status_enum = Enum(
    AssetStatus, name="asset_status", values_callable=lambda e: [m.value for m in e]
)


class Asset(TimestampMixin, Base):
    """Activo sobre el que se pide un takedown (dominio, URL, perfil de RRSS…)."""

    __tablename__ = "assets"
    __table_args__ = (
        # Un mismo objeto no se repite para el mismo cliente (ni sin cliente).
        UniqueConstraint(
            "type",
            "value",
            "client_id",
            name="uq_assets_type_value_client",
            postgresql_nulls_not_distinct=True,
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    type: Mapped[AssetType] = mapped_column(
        Enum(AssetType, name="asset_type", values_callable=lambda e: [m.value for m in e]),
        index=True,
    )
    # Valor normalizado (ver schemas/asset.py): dominio en minúsculas y punycode, URL, IP…
    value: Mapped[str] = mapped_column(Text)
    # Plataforma o servicio: Instagram, Google Play, WhatsApp, Wallapop…
    platform: Mapped[str | None] = mapped_column(String(100), default=None)
    notes: Mapped[str | None] = mapped_column(Text, default=None)
    client_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("clients.id", ondelete="RESTRICT"), index=True, default=None
    )

    status: Mapped[AssetStatus] = mapped_column(
        asset_status_enum, default=AssetStatus.DETECTED, server_default="detected", index=True
    )
    status_changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # Cuándo se detectó el activo (puede ser anterior al alta en la app).
    detected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    # Fecha de creación del dominio según WHOIS/RDAP. Solo para activos de tipo dominio.
    whois_created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )

    client: Mapped[Client | None] = relationship(back_populates="assets")
    status_changes: Mapped[list["AssetStatusChange"]] = relationship(
        back_populates="asset",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="AssetStatusChange.changed_at.desc()",
    )
