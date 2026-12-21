import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Evidence(Base):
    """Fichero de evidencia de un activo, con título y nota: lo sube el analista o lo guarda una
    herramienta (`tool_key` y `tool_run_id`, p. ej. «Contenido descargable»). Es de un caso
    (`case_id`) o, si no, del activo (las de las herramientas, hasta que se anexan a un caso). El fichero se guarda
    en settings.evidence_dir (`storage_path`, relativo) con un nombre propio, nunca con el
    original."""

    __tablename__ = "evidence"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assets.id", ondelete="CASCADE"), index=True
    )
    # Caso al que está anexada; nulo = del activo. Si se borra el caso, vuelve al activo.
    case_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("takedown_cases.id", ondelete="SET NULL"), default=None, index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    note: Mapped[str | None] = mapped_column(Text, default=None)
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(255))
    size: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))
    storage_path: Mapped[str] = mapped_column(String(512))
    # Herramienta y ejecución que lo guardaron; nulos si lo subió el analista.
    tool_key: Mapped[str | None] = mapped_column(String(64), default=None)
    tool_run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tool_runs.id", ondelete="SET NULL"), default=None
    )
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # Usuario que la subió (y su nombre en ese momento); nulos si la guardó una herramienta.
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    actor_name: Mapped[str | None] = mapped_column(String(255), default=None)
