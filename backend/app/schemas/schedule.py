from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.schedule import ScheduleSource, ScheduleStop
from app.schemas.tool import SCHEDULE_MAX_HOURS


class AssetToolScheduleRead(BaseModel):
    """Periódica de una herramienta en un activo (va en AssetRead)."""

    model_config = ConfigDict(from_attributes=True)

    tool_key: str
    source: ScheduleSource
    # Disparador que la arrancó: «create» o el estado (p. ej. «requested»).
    trigger: str | None
    # Nulo con `source = asset`: desactivada en este activo.
    interval_hours: int | None
    next_run_at: datetime | None
    started_at: datetime | None
    allow_direct: bool
    stopped_at: datetime | None
    stopped_reason: ScheduleStop | None
    active: bool


class AssetScheduleUpdate(BaseModel):
    """Periodicidad de una herramienta fijada en un activo: `inherit` = según la configuración
    general (quita el ajuste), `interval` = cada `interval_hours` en este activo, `off` =
    desactivada en este activo. Los dos últimos tienen prioridad sobre los disparadores."""

    mode: Literal["inherit", "interval", "off"]
    interval_hours: int | None = Field(default=None, ge=1, le=SCHEDULE_MAX_HOURS)

    @model_validator(mode="after")
    def _needs_interval(self) -> "AssetScheduleUpdate":
        if self.mode == "interval" and not self.interval_hours:
            raise ValueError("Indica cada cuántas horas")
        return self


class AssetSchedulesResume(BaseModel):
    """Reanudar las periódicas apagadas de un activo (todas o las de una herramienta)."""

    tool_key: str | None = None


class AssetSchedulesStop(BaseModel):
    """Apagar las periódicas en marcha de un activo (todas o las de una herramienta)."""

    reason: Literal["manual", "closure"] = "manual"
    tool_key: str | None = None



