import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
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


# Tipos que se pueden dar de alta. El resto siguen en el enum (y en la BD) con su lógica, pero
# ocultos hasta afinarlos uno a uno. Mantener sincronizado con ENABLED_ASSET_TYPES del frontend.
ENABLED_ASSET_TYPES = frozenset({AssetType.DOMAIN, AssetType.URL})


class AssetStatus(str, enum.Enum):
    """Ciclo de vida del activo. Los cambios son libres y quedan en AssetStatusChange."""

    DETECTED = "detected"  # Registrado, pendiente de revisar
    CONFIRMED = "confirmed"  # Verificado como malicioso, listo para solicitar la retirada
    REQUESTED = "requested"  # Solicitud de takedown enviada
    TAKEN_DOWN = "taken_down"  # Ya no está accesible
    REJECTED = "rejected"  # El proveedor deniega o no responde
    REACTIVATED = "reactivated"  # Estaba retirado y vuelve a estar en línea
    DISCARDED = "discarded"  # Falso positivo o fuera de alcance


class AssetNature(str, enum.Enum):
    """Naturaleza del activo según el analista. Determina el orden de las vías de takedown."""

    MALICIOUS_REGISTRATION = "malicious_registration"  # Creado para el fraude (typosquat…)
    COMPROMISED = "compromised"  # Sitio o cuenta legítimos comprometidos
    PLATFORM_ABUSE = "platform_abuse"  # Abuso de un servicio de terceros (hosting gratuito, RRSS…)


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

    # Nula = sin determinar (las vías de takedown la deducen de la antigüedad del dominio).
    nature: Mapped[AssetNature | None] = mapped_column(
        Enum(AssetNature, name="asset_nature", values_callable=lambda e: [m.value for m in e]),
        default=None,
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
    # Registrador del dominio según WHOIS/RDAP. Solo para activos de tipo dominio.
    registrar: Mapped[str | None] = mapped_column(String(255), default=None)
    registrar_iana_id: Mapped[str | None] = mapped_column(String(32), default=None)
    registrar_abuse_email: Mapped[str | None] = mapped_column(String(255), default=None)
    registrar_abuse_phone: Mapped[str | None] = mapped_column(String(64), default=None)
    # Subdominios descubiertos (herramienta «subdomains»). Solo para dominios. El listado no se
    # devuelve en AssetRead (puede ser largo): GET /assets/{id}/subdomains.
    subdomain_count: Mapped[int | None] = mapped_column(Integer, default=None)
    subdomains: Mapped[list[str] | None] = mapped_column(JSONB, default=None)
    # Registros DNS por tipo ({"MX": ["10 mx.ejemplo.com"], ...}; herramienta «dns»).
    # {} = el dominio no resuelve (NXDOMAIN o sin registros).
    dns_records: Mapped[dict[str, list[str]] | None] = mapped_column(JSONB, default=None)
    # IPs del dominio con ASN, red, organización, país, contacto de abuso y CDN (herramienta
    # «hosting»). [] = no resuelve o sin IPs.
    hosting: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB, default=None)
    # Hosts (dominio y subdominios) con web en la última ejecución de «web». El detalle de cada
    # visita (redirecciones, captura, cambios) está en web_captures.
    websites: Mapped[list[str] | None] = mapped_column(JSONB, default=None)

    client: Mapped[Client | None] = relationship(back_populates="assets")
    status_changes: Mapped[list["AssetStatusChange"]] = relationship(
        back_populates="asset",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="AssetStatusChange.changed_at.desc()",
    )
