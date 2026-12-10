import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class AuditCategory(StrEnum):
    """Registro al que pertenece una acción (`core/audit.category_for`)."""

    ACTIVITY = "activity"  # Activos, herramientas, casos, IOCs, evidencias…
    ADMIN = "admin"  # Configuración: general, herramientas, VPS, dominios legítimos, catálogo…
    USERS = "users"  # Altas y cambios de usuarios, contraseñas, inicios y cierres de sesión.


class AuditEvent(Base):
    """Registro de auditoría: una fila por acción de un usuario en la API. Lo escribe el middleware
    de `core/audit.py` (todas las peticiones que modifican algo, los intentos de login y algunas
    lecturas sensibles, como exportar IOCs o descargar evidencias). Solo se añaden filas. Cada
    acción va a un registro (`category`): actividad, administración o usuarios."""

    __tablename__ = "audit_log"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None, index=True
    )
    # Usuario en ese momento (o el que se intentó en un login fallido).
    username: Mapped[str | None] = mapped_column(String(64), default=None)
    # Endpoint (nombre de la función, p. ej. «change_asset_status»); la UI le pone etiqueta.
    action: Mapped[str] = mapped_column(String(64), index=True)
    category: Mapped[str] = mapped_column(
        String(16), default=AuditCategory.ACTIVITY.value, server_default="activity", index=True
    )
    method: Mapped[str] = mapped_column(String(10))
    path: Mapped[str] = mapped_column(String(512))
    status_code: Mapped[int] = mapped_column(Integer)
    ip: Mapped[str | None] = mapped_column(String(45), default=None)
    # Parámetros de la ruta y lo que añada el endpoint (`core/audit.note`). Nunca contraseñas ni
    # el cuerpo de la petición.
    detail: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)


class AccessLogEntry(Base):
    """Registro de acceso, como el `access.log` de Apache: una fila por petición a la API, también
    las de lectura y las rechazadas sin sesión (401). Lo escribe el mismo middleware. Se borra lo
    que tenga más de `AppSettings.access_log_days` (tarea `audit.purge_access_log`)."""

    __tablename__ = "access_log"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    ip: Mapped[str | None] = mapped_column(String(45), default=None, index=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None, index=True
    )
    # Usuario con sesión en esa petición (nulo = sin sesión, «-» en el formato de Apache).
    username: Mapped[str | None] = mapped_column(String(64), default=None)
    method: Mapped[str] = mapped_column(String(10))
    # Ruta con la query, como la pidió el cliente.
    path: Mapped[str] = mapped_column(String(2048))
    http_version: Mapped[str] = mapped_column(String(8), default="1.1")
    status_code: Mapped[int] = mapped_column(Integer, index=True)
    # Bytes de la respuesta (Content-Length); nulo si no se conoce (respuestas en streaming).
    size: Mapped[int | None] = mapped_column(Integer, default=None)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    referer: Mapped[str | None] = mapped_column(String(512), default=None)
    user_agent: Mapped[str | None] = mapped_column(String(512), default=None)
