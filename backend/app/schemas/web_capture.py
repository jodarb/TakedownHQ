import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, computed_field

from app.core.config import settings


class RedirectHop(BaseModel):
    url: str
    status: int | None = None
    via: str = "http"  # http (3xx) | browser (JavaScript, meta refresh)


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
