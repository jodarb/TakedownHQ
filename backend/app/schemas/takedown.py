import uuid
from typing import Literal

from pydantic import BaseModel

from app.models.asset import AssetNature

RouteKind = Literal[
    "registrar", "registry", "cdn", "hosting", "dns", "mail", "platform", "domain", "blocklist"
]
ChannelKind = Literal["email", "form", "phone", "web"]


class TakedownChannel(BaseModel):
    kind: ChannelKind
    value: str
    label: str
    # Canal preferido según el catálogo de proveedores.
    preferred: bool = False


class TakedownRoute(BaseModel):
    kind: RouteKind
    # 1 = la más recomendable. Las vías complementarias (bloqueo) van siempre al final.
    priority: int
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


class TakedownContext(BaseModel):
    """Hechos del activo en los que se basan las vías (se muestran al analista)."""

    nature: AssetNature | None = None
    # True si la naturaleza no la ha fijado el analista y se deduce de la antigüedad.
    nature_inferred: bool = False
    domain_age_days: int | None = None
    recently_registered: bool | None = None
    resolves: bool | None = None
    behind_cdn: list[str] = []


class TakedownRoutes(BaseModel):
    applicable: bool
    context: TakedownContext | None = None
    routes: list[TakedownRoute] = []
    # Herramientas que conviene ejecutar para completar las vías (claves del catálogo).
    missing_tools: list[str] = []
