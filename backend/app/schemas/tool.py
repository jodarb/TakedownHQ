import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.asset import AssetStatus, AssetType
from app.models.tool import ToolRunStatus, ToolTrigger

# Intervalo máximo de una periódica: 90 días.
SCHEDULE_MAX_HOURS = 24 * 90


class ToolConfigUpdate(BaseModel):
    enabled: bool
    trigger_on_create: bool = False
    trigger_statuses: list[AssetStatus] = Field(default_factory=list)
    # Modo de cada disparador: nulo = una vez; N horas (de 1 h a 90 días) = arranca una periódica
    # en el activo. `status_intervals`: estado → horas (solo estados de `trigger_statuses`).
    create_interval_hours: int | None = Field(default=None, ge=1, le=SCHEDULE_MAX_HOURS)
    status_intervals: dict[AssetStatus, int] = Field(default_factory=dict)
    # Parámetros propios de la herramienta (ToolRead.settings_schema).
    settings: dict[str, int] = Field(default_factory=dict)
    # Salir por el VPS (solo si ToolRead.supports_vps).
    use_vps: bool = False
    # Permiso expreso para que las ejecuciones automáticas salgan por la IP del servidor cuando no
    # usa el VPS (solo si ToolRead.supports_vps).
    allow_direct: bool = False
    # Rotar el user agent (todos los de la lista) o solo el principal (solo si
    # ToolRead.needs_user_agents). Vale para las automáticas y por defecto para las manuales.
    ua_rotation: bool = True

    @model_validator(mode="after")
    def _intervals(self) -> "ToolConfigUpdate":
        for hours in self.status_intervals.values():
            if not 1 <= hours <= SCHEDULE_MAX_HOURS:
                raise ValueError(f"El intervalo debe estar entre 1 y {SCHEDULE_MAX_HOURS} horas")
        return self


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


class ToolApiKeyRead(BaseModel):
    """Clave de API de la herramienta, sin su valor (nunca sale por la API)."""

    name: str
    label: str
    env: str
    help: str = ""
    url: str = ""
    # De dónde viene la que se usa: "web" (Configuración → Herramientas), "env" o nulo (sin clave).
    source: str | None = None
    # Hay valor en el .env (aunque mande el de la web).
    in_env: bool = False
    # La guardada en la web no se puede descifrar (cambió SECRETS_ENCRYPTION_KEY).
    error: str | None = None


class ToolApiKeysUpdate(BaseModel):
    """Claves a guardar (cifradas) o a quitar (`null` o vacío). Las que no se envían no cambian."""

    keys: dict[str, str | None]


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
    # Tipos de activo en los que solo se ejecuta a mano (p. ej. Subdominios en URLs).
    manual_only_types: list[AssetType] = []
    # Usa un diccionario editable (la UI muestra su subida); ver ToolWordlistRead.
    needs_wordlist: bool = False
    # Qué guarda el diccionario, en plural («rutas», «acortadores»).
    wordlist_noun: str = "rutas"
    # Toca al objetivo: admite «Salir por el VPS» (config.use_vps).
    supports_vps: bool = False
    # Usa la lista de dominios legítimos; `legit_domains_usage` dice para qué (la UI lo enlaza).
    needs_legit_domains: bool = False
    legit_domains_usage: str = ""
    # Visita al objetivo con los user agents de la rotación: admite `config.ua_rotation` y el
    # parámetro `ua_rotation` en la ejecución manual.
    needs_user_agents: bool = False
    # Criterios de la herramienta, uno por línea (ayuda en Configuración → Herramientas).
    criteria: list[str] = []
    # Claves de servicios de terceros (las de la web mandan sobre las del .env).
    api_keys: list[ToolApiKeyRead] = []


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
    # Usuario que la lanzó a mano (nombre en ese momento).
    actor_name: str | None = None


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
