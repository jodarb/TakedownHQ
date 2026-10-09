import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.asset import AssetStatus, AssetType
from app.models.tool import ToolRunStatus, ToolTrigger


class ToolConfigUpdate(BaseModel):
    enabled: bool
    trigger_on_create: bool = False
    trigger_statuses: list[AssetStatus] = Field(default_factory=list)
    # Entre 1 hora y 90 días; nulo = sin ejecución periódica.
    schedule_interval_hours: int | None = Field(default=None, ge=1, le=24 * 90)
    # Parámetros propios de la herramienta (ToolRead.settings_schema).
    settings: dict[str, int] = Field(default_factory=dict)
    # Salir por el VPS (solo si ToolRead.supports_vps).
    use_vps: bool = False


class ToolConfigRead(ToolConfigUpdate):
    model_config = ConfigDict(from_attributes=True)

    updated_at: datetime


class ToolSettingRead(BaseModel):
    key: str
    label: str
    default: int
    minimum: int
    maximum: int
    help: str


class ToolRead(BaseModel):
    key: str
    name: str
    description: str
    asset_types: list[AssetType]
    writes: list[str]
    settings_schema: list[ToolSettingRead]
    config: ToolConfigRead
    # Solo se ejecuta a mano (la UI oculta los disparadores y la periodicidad).
    manual_only: bool = False
    # Usa un diccionario editable (la UI muestra su subida); ver ToolWordlistRead.
    needs_wordlist: bool = False
    # Toca al objetivo: admite «Salir por el VPS» (config.use_vps).
    supports_vps: bool = False


class ToolWordlistRead(BaseModel):
    tool_key: str
    filename: str
    line_count: int
    updated_at: datetime
    # Primeras líneas, para verificar el contenido en la UI.
    preview: list[str] = []


class ToolRunCreate(BaseModel):
    """Parámetros de una ejecución manual. Para «dirbuster» en dominios: los host elegidos."""

    params: dict[str, Any] | None = None


class ToolRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tool_key: str
    trigger: ToolTrigger
    status: ToolRunStatus
    params: dict[str, Any] | None = None
    output: dict[str, Any] | None
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class ToolRunPage(BaseModel):
    total: int
    items: list[ToolRunRead]


class AssetPropertyChangeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    field: str
    old_value: str | None
    new_value: str | None
    tool_key: str
    tool_run_id: uuid.UUID | None
    changed_at: datetime
