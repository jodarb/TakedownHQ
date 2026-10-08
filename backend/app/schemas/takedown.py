import uuid
from typing import Literal

from pydantic import BaseModel

from app.models.asset import AssetNature
from app.schemas.provider import ChannelKind, ProviderCreate

RouteKind = Literal[
    "registrar", "registry", "cdn", "hosting", "dns", "mail", "platform", "domain", "blocklist"
]


class TakedownChannel(BaseModel):
    kind: ChannelKind
    value: str
    label: str
    # Canal preferido según el catálogo de proveedores.
    preferred: bool = False
    # Enlace de referencia, no de denuncia (ficha del TLD en IANA, web del operador del registro):
    # no cuenta como canal de reporte para proponer la vía.
    informational: bool = False


class TakedownRoute(BaseModel):
    kind: RouteKind
    # 1 = la más recomendable. Las vías complementarias (bloqueo) van siempre al final.
    priority: int
    # Otros servicios del mismo proveedor fusionados en esta vía (p. ej. hosting que también sirve
    # el DNS): una sola vía por proveedor del catálogo.
    also_kinds: list[RouteKind] = []
    # Con qué se ha identificado la vía: claves de herramienta («whois», «dns», «hosting»…) o
    # «catalog» si sale solo del catálogo de proveedores (plataforma, registro del TLD, bloqueo).
    found_by: list[str] = []
    provider: str | None
    # Proveedor del catálogo que se ha reconocido (para enlazar a su ficha).
    provider_id: uuid.UUID | None = None
    reason: str
    channels: list[TakedownChannel]
    complementary: bool = False
    notes: list[str] = []
    # Vía heredada de otro activo (p. ej. el dominio de una URL).
    via_asset_id: uuid.UUID | None = None
    via_asset_value: str | None = None
    # Dominio que conviene registrar como activo para completar las vías (kind «domain»).
    suggest_domain: str | None = None
    # Proveedor descubierto que no está en el catálogo: datos para darlo de alta (nombre, tipo,
    # regla para reconocerlo la próxima vez y canales conocidos). Solo si `provider_id` es nulo.
    suggest_provider: ProviderCreate | None = None
    # Proveedor del catálogo con nombre equivalente al descubierto (p. ej. «Raiola Networks S.L.»
    # para los NS de raiolanetworks.es): se propone añadirle la regla en vez de crear otro.
    suggest_existing_provider_id: uuid.UUID | None = None
    suggest_existing_provider: str | None = None


class TakedownContext(BaseModel):
    """Hechos del activo en los que se basan las vías (se muestran al analista)."""

    # La que fijó el analista; nunca se deduce (None = indeterminada).
    nature: AssetNature | None = None
    domain_age_days: int | None = None
    recently_registered: bool | None = None
    resolves: bool | None = None
    behind_cdn: list[str] = []


class TakedownRoutes(BaseModel):
    applicable: bool
    context: TakedownContext | None = None
    # Solo las vías con al menos un canal de reporte del proveedor (catálogo o herramientas).
    routes: list[TakedownRoute] = []
    # Proveedores identificados sin canal de reporte todavía: no se proponen como vía, pero se
    # listan para poder darlos de alta en el catálogo con su canal.
    without_channel: list[TakedownRoute] = []
    # Herramientas que conviene ejecutar para completar las vías (claves del catálogo).
    missing_tools: list[str] = []
