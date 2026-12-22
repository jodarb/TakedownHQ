import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class ToolTrigger(str, enum.Enum):
    MANUAL = "manual"
    ON_CREATE = "on_create"  # Al registrar el activo
    ON_STATUS_CHANGE = "on_status_change"  # Al pasar a uno de los estados configurados
    SCHEDULED = "scheduled"  # Ejecución periódica (Celery Beat)


class ToolRunStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"


def _values(e: type[enum.Enum]) -> list[str]:
    return [m.value for m in e]


class ToolConfig(TimestampMixin, Base):
    """Configuración de una herramienta del catálogo (app/tools). Una fila por herramienta."""

    __tablename__ = "tool_configs"

    tool_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    enabled: Mapped[bool] = mapped_column(default=True)
    trigger_on_create: Mapped[bool] = mapped_column(default=False)
    # Estados (AssetStatus) que disparan la herramienta al cambiar a ellos.
    trigger_statuses: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    # Modo de cada disparador: nulo = ejecuta la herramienta una vez; N = la ejecuta y arranca una
    # periódica cada N horas sobre el activo (asset_tool_schedules).
    create_interval_hours: Mapped[int | None] = mapped_column(Integer, default=None)
    # Estado (de trigger_statuses) → intervalo; los que no están, una vez.
    status_intervals: Mapped[dict[str, int]] = mapped_column(
        JSONB, default=dict, server_default="{}"
    )
    # Parámetros propios de la herramienta (Tool.settings_schema), p. ej. {"max_hosts": 50}.
    settings: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    # Salir por el VPS (solo herramientas con Tool.supports_vps). Si el túnel no está disponible,
    # la ejecución falla: nunca sale por la IP del servidor.
    use_vps: Mapped[bool] = mapped_column(default=False, server_default="false")
    # Permiso expreso para que sus ejecuciones automáticas (disparadores y periódicas) salgan por
    # la IP del servidor cuando no usa el VPS. Sin él, solo se ejecuta a mano (con aviso) o cuando
    # el usuario lo acepta al dar de alta o cambiar de estado (`allow_direct`).
    allow_direct: Mapped[bool] = mapped_column(default=False, server_default="false")
    # Rotación de user agents (solo herramientas con Tool.needs_user_agents) en las ejecuciones
    # automáticas y por defecto en las manuales: todos los de la lista o solo el principal.
    ua_rotation: Mapped[bool] = mapped_column(default=True, server_default="true")
    # Claves de API guardadas desde la web (Tool.api_keys): nombre → valor cifrado (core/secrets).
    # Nunca salen por la API. Mandan sobre la variable del .env.
    api_keys: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict, server_default="{}")


class ToolRun(Base):
    """Ejecución de una herramienta sobre un activo."""

    __tablename__ = "tool_runs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tool_key: Mapped[str] = mapped_column(String(64), index=True)
    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assets.id", ondelete="CASCADE"), index=True
    )
    trigger: Mapped[ToolTrigger] = mapped_column(
        Enum(ToolTrigger, name="tool_trigger", values_callable=_values)
    )
    status: Mapped[ToolRunStatus] = mapped_column(
        Enum(ToolRunStatus, name="tool_run_status", values_callable=_values),
        default=ToolRunStatus.PENDING,
    )
    # Parámetros de la ejecución manual (p. ej. {"targets": ["ejemplo.com"]} de dirbuster).
    params: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
    # Resumen de lo que devolvió la herramienta (p. ej. registrador, expiración…).
    output: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
    error: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    # Usuario que la lanzó a mano (y su nombre en ese momento); nulos en las automáticas.
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    actor_name: Mapped[str | None] = mapped_column(String(255), default=None)


class ToolWordlist(TimestampMixin, Base):
    """Diccionario de una herramienta (hoy solo «dirbuster»): una ruta por línea. Al subir un
    fichero nuevo se reemplaza por completo. Una fila por herramienta."""

    __tablename__ = "tool_wordlists"

    tool_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    filename: Mapped[str] = mapped_column(String(255))
    content: Mapped[str] = mapped_column(Text)
    line_count: Mapped[int] = mapped_column(Integer, default=0)
