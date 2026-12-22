import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator

from app.core.config import settings


class RedirectHop(BaseModel):
    url: str
    status: int | None = None
    via: str = "http"  # http (3xx) | browser (JavaScript, meta refresh)


class WebCaptureVariant(BaseModel):
    """Visita con otro user agent que vio un contenido distinto del principal."""

    label: str
    user_agent: str | None = None
    mobile: bool = False
    reachable: bool = False
    requested_url: str | None = None
    final_url: str | None = None
    status_code: int | None = None
    title: str | None = None
    redirect_chain: list[RedirectHop] = Field(default_factory=list)
    error: str | None = None
    analysis: dict[str, Any] | None = None
    # Qué la distingue de la visita principal.
    differences: list[str] = Field(default_factory=list)
    screenshot_path: str | None = Field(default=None, exclude=True)
    # La rellena WebCaptureRead (necesita el id de la captura).
    screenshot_url: str | None = None


class WebCaptureRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    host: str
    # Ruta descubierta por «dirbuster» (p. ej. "/admin/"); nulo = captura de la raíz del host.
    path: str | None = None
    captured_at: datetime
    reachable: bool
    requested_url: str | None
    final_url: str | None
    status_code: int | None
    content_length: int | None = None
    content_type: str | None = None
    title: str | None
    redirect_chain: list[RedirectHop]
    visual_hash: str | None
    error: str | None
    changed: bool
    change_summary: str | None
    # Formularios y campos sensibles, destinos de los datos e indicadores de kit.
    analysis: dict[str, Any] | None = None
    # Certificado TLS: emisor, fechas, SAN y `foreign_sans` (dominios hermanos). Al leerlo, los
    # hermanos legítimos van aparte en `legit_sans` (legit_domain_service.filter_tls).
    tls: dict[str, Any] | None = None
    screenshot_path: str | None = None
    # Rotación de user agents: el principal (el de esta captura), todos los que se probaron y los
    # que vieron un contenido distinto. Vacíos en las capturas sin rotación.
    user_agent: str | None = None
    user_agents_checked: list[str] = Field(default_factory=list)
    ua_variants: list[WebCaptureVariant] = Field(default_factory=list)

    @model_validator(mode="after")
    def variant_urls(self) -> "WebCaptureRead":
        base = f"{settings.api_v1_prefix}/web-captures/{self.id}/screenshot"
        for i, variant in enumerate(self.ua_variants):
            variant.screenshot_url = f"{base}?variant={i}" if variant.screenshot_path else None
        return self

    @computed_field  # type: ignore[prop-decorator]
    @property
    def screenshot_url(self) -> str | None:
        if not self.screenshot_path:
            return None
        return f"{settings.api_v1_prefix}/web-captures/{self.id}/screenshot"


class WebCapturePage(BaseModel):
    total: int
    items: list[WebCaptureRead]


class WebHostSummary(BaseModel):
    """Estado actual de un host del activo: su última captura y su historial resumido."""

    host: str
    captures: int
    last_change_at: datetime | None
    latest: WebCaptureRead

    @classmethod
    def from_row(cls, row: dict[str, Any], latest: WebCaptureRead) -> "WebHostSummary":
        return cls(
            host=row["latest"].host,
            captures=row["captures"],
            last_change_at=row["last_change_at"],
            latest=latest,
        )
