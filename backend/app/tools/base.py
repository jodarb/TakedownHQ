import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, ClassVar

from app.models.asset import AssetStatus, AssetType


@dataclass(frozen=True)
class AssetSnapshot:
    """Datos del activo que recibe una herramienta. Las herramientas no tocan la BD."""

    id: uuid.UUID
    type: AssetType
    value: str
    status: AssetStatus
    whois_created_at: datetime | None
    registrar: str | None
    subdomain_count: int | None
    dns_records: dict[str, list[str]] | None


@dataclass
class ToolResult:
    # Propiedades del activo a modificar (solo las declaradas en Tool.writes).
    changes: dict[str, Any] = field(default_factory=dict)
    # Resumen serializable a JSON que se guarda en la ejecución y se muestra en la UI.
    output: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class DefaultConfig:
    """Configuración inicial de la herramienta (luego se edita desde la UI)."""

    enabled: bool = True
    trigger_on_create: bool = False
    trigger_statuses: tuple[AssetStatus, ...] = ()
    schedule_interval_hours: int | None = None


class ToolError(Exception):
    """Fallo esperado de una herramienta (sin datos, servicio caído…). Se guarda en la ejecución."""


class Tool(ABC):
    key: ClassVar[str]
    name: ClassVar[str]
    description: ClassVar[str]
    asset_types: ClassVar[frozenset[AssetType]]
    # Propiedades del activo que la herramienta puede modificar.
    writes: ClassVar[tuple[str, ...]] = ()
    default_config: ClassVar[DefaultConfig] = DefaultConfig()

    @abstractmethod
    def run(self, asset: AssetSnapshot) -> ToolResult:
        """Se ejecuta en el worker de Celery (síncrono, puede salir a la red)."""
