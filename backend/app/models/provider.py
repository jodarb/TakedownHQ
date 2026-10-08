import enum
import uuid
from typing import Any

from sqlalchemy import String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class ProviderKind(str, enum.Enum):
    REGISTRAR = "registrar"
    REGISTRY = "registry"  # Operador de un TLD
    HOSTING = "hosting"
    CDN = "cdn"
    DNS = "dns"
    MAIL = "mail"
    PLATFORM = "platform"  # RRSS, marketplaces, tiendas de apps, servicios web de terceros…
    BLOCKLIST = "blocklist"  # Safe Browsing, SmartScreen…: no retiran, bloquean


class Provider(TimestampMixin, Base):
    """Catálogo de proveedores a los que se dirigen los takedowns (ver schemas/provider.py)."""

    __tablename__ = "providers"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), unique=True)
    # Valores de ProviderKind. Un proveedor puede ser varias cosas (Cloudflare: registrador, CDN…).
    kinds: Mapped[list[str]] = mapped_column(JSONB, default=list)
    # Valores de AssetType a los que aplica; vacío = todos.
    asset_types: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    # Reglas para reconocerlo en un activo: iana_ids, asns, ns_suffixes, mx_suffixes,
    # host_suffixes, platforms, tlds.
    match_rules: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    # Canales de takedown: [{kind, value, label, preferred}].
    channels: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default="[]")
    notes: Mapped[str | None] = mapped_column(Text, default=None)
    active: Mapped[bool] = mapped_column(default=True, server_default="true")
