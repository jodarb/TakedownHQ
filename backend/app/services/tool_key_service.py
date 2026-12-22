"""Claves de API de las herramientas (`Tool.api_keys`).

Cada clave se puede guardar desde la web (Configuración → Herramientas, solo `settings.manage`),
cifrada con `core/secrets` en `tool_configs.api_keys`, o ir en su variable del .env. **Manda la de
la web**; si no hay, la del .env. Los valores nunca salen por la API: solo de dónde viene cada una.
"""

import string
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import secrets
from app.core.config import settings as app_config
from app.models.tool import ToolConfig
from app.tools import TOOLS, Tool, ToolApiKey

MAX_LENGTH = 512
# Las claves van en cabeceras HTTP o en la URL: ASCII imprimible y sin espacios.
_ALLOWED = set(string.ascii_letters + string.digits + string.punctuation)

WEB = "web"
ENV = "env"


class ToolKeyError(ValueError):
    pass


def _env_value(spec: ToolApiKey) -> str | None:
    return getattr(app_config, spec.env.lower(), None) or None


def _web_value(config: ToolConfig | None, spec: ToolApiKey) -> str | None:
    """Valor guardado desde la web, en claro. Lanza SecretsError si no se puede descifrar."""
    stored = ((config.api_keys if config else None) or {}).get(spec.name)
    return secrets.decrypt(stored) if stored else None


def resolve(tool: Tool, config: ToolConfig | None) -> dict[str, str]:
    """Claves en claro para la ejecución (`params["api_keys"]`): la de la web o la del .env. Una
    guardada en la web que no se puede descifrar (cambió SECRETS_ENCRYPTION_KEY) no se usa ni se
    sustituye por la del .env: la fuente queda sin clave y la UI lo avisa."""
    keys: dict[str, str] = {}
    for spec in tool.api_keys:
        try:
            value = _web_value(config, spec)
        except secrets.SecretsError:
            continue
        value = value or _env_value(spec)
        if value:
            keys[spec.name] = value
    return keys


def describe(tool: Tool, config: ToolConfig | None) -> list[dict[str, Any]]:
    """Estado de cada clave para la UI, sin valores: de dónde viene (`web`, `env` o nada)."""
    out: list[dict[str, Any]] = []
    stored = (config.api_keys if config else None) or {}
    for spec in tool.api_keys:
        error = None
        source = None
        if stored.get(spec.name):
            source = WEB
            try:
                _web_value(config, spec)
            except secrets.SecretsError as e:
                error = str(e)
        elif _env_value(spec):
            source = ENV
        out.append(
            {
                "name": spec.name,
                "label": spec.label,
                "env": spec.env,
                "help": spec.help,
                "url": spec.url,
                "source": source,
                "in_env": bool(_env_value(spec)),
                "error": error,
            }
        )
    return out


def clean(value: str) -> str:
    value = value.strip()
    if not value:
        raise ToolKeyError("La clave está vacía")
    if len(value) > MAX_LENGTH:
        raise ToolKeyError(f"La clave tiene más de {MAX_LENGTH} caracteres")
    if not set(value) <= _ALLOWED:
        raise ToolKeyError("La clave solo puede tener caracteres ASCII imprimibles, sin espacios")
    return value


async def set_keys(
    db: AsyncSession, config: ToolConfig, values: dict[str, str | None]
) -> ToolConfig:
    """Guarda (cifradas) o quita (`None` o vacío) las claves nombradas; las demás no cambian."""
    tool = TOOLS[config.tool_key]
    known = {k.name for k in tool.api_keys}
    unknown = set(values) - known
    if unknown:
        raise ToolKeyError(f"Clave desconocida: {', '.join(sorted(unknown))}")
    stored = dict(config.api_keys or {})
    for name, value in values.items():
        if value is None or not value.strip():
            stored.pop(name, None)
            continue
        try:
            stored[name] = secrets.encrypt(clean(value))
        except secrets.SecretsError as e:
            raise ToolKeyError(f"No se puede guardar cifrada: {e}") from e
    config.api_keys = stored
    await db.commit()
    await db.refresh(config)
    return config
