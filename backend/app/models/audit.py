import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class AuditEvent(Base):
    """Registro de auditoría: una fila por acción de un usuario en la API. Lo escribe el middleware
    de `core/audit.py` (todas las peticiones que modifican algo, los intentos de login y algunas
    lecturas sensibles, como exportar IOCs o descargar evidencias). Solo se añaden filas."""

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
    method: Mapped[str] = mapped_column(String(10))
    path: Mapped[str] = mapped_column(String(512))
    status_code: Mapped[int] = mapped_column(Integer)
    ip: Mapped[str | None] = mapped_column(String(45), default=None)
    # Parámetros de la ruta y lo que añada el endpoint (`core/audit.note`). Nunca contraseñas ni
    # el cuerpo de la petición.
    detail: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
