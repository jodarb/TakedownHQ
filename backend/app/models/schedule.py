import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class ScheduleSource(str, enum.Enum):
    # La arrancó un disparador de la herramienta en modo periódico (alta o cambio de estado).
    TRIGGER = "trigger"
    # La fijó un usuario en el activo: tiene prioridad sobre los disparadores.
    ASSET = "asset"


class ScheduleStop(str, enum.Enum):
    """Por qué está apagada una periódica (nulo = en marcha)."""

    # A mano: desde el activo o con «Quitar periódicas» en la lista.
    MANUAL = "manual"
    # Al pasar el activo a un estado de cierre, a petición del usuario.
    CLOSURE = "closure"
    # Medida de seguridad: N días sin cambio de estado (`schedule_inactivity_days`, 30 por
    # defecto). Se reanuda con el siguiente cambio.
    INACTIVITY = "inactivity"


class AssetToolSchedule(TimestampMixin, Base):
    """Ejecución periódica de una herramienta sobre un activo. Una fila por (activo, herramienta).

    La arranca un disparador en modo periódico (`source = trigger`; el más reciente sustituye al
    anterior) o la fija el usuario en el activo (`source = asset`, con prioridad: los disparadores
    no la tocan). `interval_hours` nulo con `source = asset` = «desactivada en este activo». Una vez
    en marcha no se apaga sola, salvo por la medida de seguridad de N días sin cambio de estado.
    """

    __tablename__ = "asset_tool_schedules"
    __table_args__ = (UniqueConstraint("asset_id", "tool_key", name="uq_asset_tool_schedule"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assets.id", ondelete="CASCADE"), index=True
    )
    tool_key: Mapped[str] = mapped_column(String(64))
    source: Mapped[ScheduleSource] = mapped_column(
        Enum(ScheduleSource, name="schedule_source", values_callable=lambda e: [m.value for m in e])
    )
    # Disparador que la arrancó (`create` o el estado, p. ej. `requested`), si `source = trigger`.
    trigger: Mapped[str | None] = mapped_column(String(32), default=None)
    interval_hours: Mapped[int | None] = mapped_column(Integer, default=None)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    # Desde cuándo está en marcha (cuenta para la medida de N días sin cambio de estado).
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    # Permiso expreso del usuario para salir por la IP del servidor si la herramienta toca al
    # objetivo sin VPS (se pide al arrancarla).
    allow_direct: Mapped[bool] = mapped_column(default=False, server_default="false")
    stopped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    stopped_reason: Mapped[ScheduleStop | None] = mapped_column(
        Enum(ScheduleStop, name="schedule_stop", values_callable=lambda e: [m.value for m in e]),
        default=None,
    )

    @property
    def active(self) -> bool:
        return self.interval_hours is not None and self.stopped_at is None
