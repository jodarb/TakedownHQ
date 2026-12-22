import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class WebCapture(Base):
    """Visita a un host (dominio o subdominio) del activo: respuesta, redirecciones, huellas para
    detectar cambios y ruta de la captura (en settings.captures_dir). Se guardan todas."""

    __tablename__ = "web_captures"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assets.id", ondelete="CASCADE"), index=True
    )
    tool_run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tool_runs.id", ondelete="SET NULL"), default=None
    )
    host: Mapped[str] = mapped_column(String(253), index=True)
    # Ruta descubierta por «dirbuster» (p. ej. "/admin/"). Nulo = captura de la raíz del host
    # (herramienta «web»). Las entradas por host del listado de Webs usan solo las de ruta nula.
    path: Mapped[str | None] = mapped_column(Text, default=None)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    reachable: Mapped[bool] = mapped_column(Boolean)
    # Tamaño y tipo del contenido (sondeo de «dirbuster»; nulos en capturas de la herramienta «web»).
    content_length: Mapped[int | None] = mapped_column(Integer, default=None)
    content_type: Mapped[str | None] = mapped_column(String(255), default=None)
    requested_url: Mapped[str | None] = mapped_column(Text, default=None)
    final_url: Mapped[str | None] = mapped_column(Text, default=None)
    status_code: Mapped[int | None] = mapped_column(Integer, default=None)
    title: Mapped[str | None] = mapped_column(Text, default=None)
    # [{url, status, via: http|browser}] desde la URL pedida hasta la final.
    redirect_chain: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default="[]"
    )
    text_hash: Mapped[str | None] = mapped_column(String(64), default=None)
    visual_hash: Mapped[str | None] = mapped_column(String(16), default=None)
    screenshot_path: Mapped[str | None] = mapped_column(Text, default=None)
    error: Mapped[str | None] = mapped_column(Text, default=None)
    # Resultado de comparar con la captura anterior del mismo host.
    changed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    change_summary: Mapped[str | None] = mapped_column(Text, default=None)
    # Análisis de phishing (tools/phishing.analyze): formularios y campos sensibles, destinos de
    # los datos e indicadores de kit. Nulo en capturas anteriores a este análisis.
    analysis: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
    # Certificado TLS del host (puerto 443): emisor, fechas, SAN y dominios hermanos.
    tls: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
    # Rotación de user agents (tools/user_agents.py): etiqueta del principal (el de esta captura)
    # y de todos los que se probaron, en orden. Vacío en las capturas sin rotación.
    user_agent: Mapped[str | None] = mapped_column(String(100), default=None)
    user_agents_checked: Mapped[list[str]] = mapped_column(
        JSONB, default=list, server_default="[]"
    )
    # Visitas con otros user agents que vieron un contenido distinto del principal: [{label,
    # user_agent, mobile, reachable, requested_url, final_url, status_code, title, redirect_chain,
    # visual_hash, screenshot_path, error, analysis, differences}]. Su captura se sirve con
    # `GET /web-captures/{id}/screenshot?variant=<índice>`.
    ua_variants: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default="[]"
    )
