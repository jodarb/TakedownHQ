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
    subdomains: list[str] | None
    dns_records: dict[str, list[str]] | None
    # Plataforma puesta en el activo (a mano o por «Detección de plataforma»).
    platform: str | None = None


@dataclass
class ToolResult:
    # Propiedades del activo a modificar (solo las declaradas en Tool.writes).
    changes: dict[str, Any] = field(default_factory=dict)
    # Resumen serializable a JSON que se guarda en la ejecución y se muestra en la UI.
    output: dict[str, Any] = field(default_factory=dict)
    # Visitas web (herramienta «web»): el runner las compara con la anterior del mismo host, guarda
    # la captura en disco y las registra en web_captures. Ver tools/web.py para el formato.
    captures: list[dict[str, Any]] = field(default_factory=list)
    # Cambio de estado que el runner aplica al activo (con su nota en el historial), solo si la
    # herramienta lo decide (p. ej. «¿Sigue en línea?» con el cambio automático activado).
    status_change: tuple[AssetStatus, str] | None = None
    # Ficheros que el runner guarda como evidencia del activo (p. ej. «Contenido descargable»):
    # {content_b64, sha256, size, filename, content_type, title, note}. El runner comprueba el
    # hash y no repite un fichero que el activo ya tenga como evidencia.
    files: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True)
class ToolSetting:
    """Parámetro configurable de una herramienta (se edita en Configuración → Herramientas)."""

    key: str
    label: str
    default: int
    minimum: int
    maximum: int
    help: str = ""


@dataclass(frozen=True)
class ToolApiKey:
    """Clave de un servicio de terceros que usa la herramienta. Un admin la guarda en
    Configuración → Herramientas (cifrada en `tool_configs.api_keys`) o va en `env` del .env; la de
    la web manda. El worker pasa las resueltas en `params["api_keys"]` = {name: valor}."""

    name: str
    label: str
    env: str  # Variable del .env (y atributo de app.core.config.settings en minúsculas)
    help: str = ""
    url: str = ""  # Dónde se consigue


@dataclass(frozen=True)
class DefaultConfig:
    """Configuración inicial de la herramienta (luego se edita desde la UI)."""

    enabled: bool = True
    trigger_on_create: bool = False
    trigger_statuses: tuple[AssetStatus, ...] = ()
    # Disparadores en modo periódico: el alta (horas) y los estados que arrancan una periódica.
    create_interval_hours: int | None = None
    status_intervals: tuple[tuple[AssetStatus, int], ...] = ()


class ToolError(Exception):
    """Fallo esperado de una herramienta (sin datos, servicio caído…). Se guarda en la ejecución."""


class Tool(ABC):
    key: ClassVar[str]
    name: ClassVar[str]
    description: ClassVar[str]
    asset_types: ClassVar[frozenset[AssetType]]
    # Propiedades del activo que la herramienta puede modificar.
    writes: ClassVar[tuple[str, ...]] = ()
    # De esas, las que se actualizan sin anotarlas en el registro de cambios (p. ej. la hora de la
    # última comprobación, que cambia en cada ejecución).
    unlogged: ClassVar[tuple[str, ...]] = ()
    default_config: ClassVar[DefaultConfig] = DefaultConfig()
    settings_schema: ClassVar[tuple[ToolSetting, ...]] = ()
    # Solo se ejecuta a mano (nunca por disparadores ni de forma periódica): la UI oculta su
    # configuración de disparadores y el planificador la ignora.
    manual_only: ClassVar[bool] = False
    # Tipos de activo en los que solo se ejecuta a mano (p. ej. Subdominios en URLs: el dominio de
    # una URL suele ser una plataforma legítima con miles de subdominios).
    manual_only_types: ClassVar[frozenset[AssetType]] = frozenset()
    # Necesita el diccionario editable (tool_wordlists): el worker se lo pasa en `params["paths"]`.
    needs_wordlist: ClassVar[bool] = False
    # Toca al objetivo (lo visita o lo sondea): admite «Salir por el VPS» (ToolConfig.use_vps). Si
    # está activado, el worker levanta el túnel y le pasa la salida en `params["egress"]` =
    # {mode: "vps", name, proxy, net}; si no, `params["egress"]` = {} (salida directa).
    supports_vps: ClassVar[bool] = False
    # Usa la lista de dominios legítimos (tabla legit_domains): el worker se la pasa en
    # `params["legit_domains"]`. `legit_domains_usage` explica en la UI para qué la usa.
    needs_legit_domains: ClassVar[bool] = False
    legit_domains_usage: ClassVar[str] = ""
    # Usa los dominios de servicio de los proveedores activos del catálogo: el worker se los pasa en
    # `params["platform_catalog"]` = [{name, host_suffixes}] (ver tools/platforms.py).
    needs_platform_catalog: ClassVar[bool] = False
    # Visita la web con varios user agents (rotación, tools/user_agents.py): el worker le pasa en
    # `params["user_agents"]` los de por defecto y los añadidos en Configuración → General.
    needs_user_agents: ClassVar[bool] = False
    # Qué guarda su diccionario (needs_wordlist), en plural: «rutas», «acortadores»… La UI lo usa
    # en la tarjeta de Configuración → Herramientas.
    wordlist_noun: ClassVar[str] = "rutas"
    # Necesita la última captura de «Webs y capturas» de la propia URL (raíz del host, sin ruta): el
    # worker se la pasa en `params["capture"]` = {requested_url, final_url, status_code,
    # redirect_chain, captured_at, reachable}, o None si no hay ninguna.
    needs_last_capture: ClassVar[bool] = False
    # Claves de servicios de terceros (ver ToolApiKey): llegan en `params["api_keys"]`.
    api_keys: ClassVar[tuple["ToolApiKey", ...]] = ()
    # Criterios de la herramienta (qué decide y por qué), uno por línea. La UI los muestra como
    # ayuda en Configuración → Herramientas.
    criteria: ClassVar[tuple[str, ...]] = ()

    @abstractmethod
    def run(
        self, asset: AssetSnapshot, settings: dict[str, Any], params: dict[str, Any]
    ) -> ToolResult:
        """Se ejecuta en el worker de Celery (síncrono, puede salir a la red). `settings` trae los
        parámetros de `settings_schema` ya validados y con sus valores por defecto. `params` trae
        los parámetros propios de la ejecución manual (p. ej. los hosts elegidos) y, si la
        herramienta lo pide, el diccionario en `params["paths"]`."""

    def resolve_settings(self, stored: dict[str, Any] | None) -> dict[str, Any]:
        """Valores guardados dentro de rango, o el valor por defecto."""
        stored = stored or {}
        result: dict[str, Any] = {}
        for s in self.settings_schema:
            value = stored.get(s.key, s.default)
            result[s.key] = (
                value if isinstance(value, int) and s.minimum <= value <= s.maximum else s.default
            )
        return result

    def manual_only_for(self, asset_type: AssetType) -> bool:
        """Solo se ejecuta a mano en activos de este tipo (sin disparadores ni periódica)."""
        return self.manual_only or asset_type in self.manual_only_types
