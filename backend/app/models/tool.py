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
    # Intervalo de la ejecución periódica; nulo = sin ejecución periódica.
    schedule_interval_hours: Mapped[int | None] = mapped_column(Integer, default=None)
    # Parámetros propios de la herramienta (Tool.settings_schema), p. ej. {"max_hosts": 50}.
    settings: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")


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
    # Resumen de lo que devolvió la herramienta (p. ej. registrador, expiración…).
    output: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
    error: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
