"""Exportación CSV de la lista de activos: los mismos filtros y el mismo orden que la lista, con
las columnas visibles (las de la configuración) o con todas (`ASSET_LIST_COLUMNS`). Cabeceras y
valores como en la UI (en español, valores defanged); las fechas, completas y en UTC."""

import csv
import io
import re
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.scope import FULL, ClientScope
from app.models.app_settings import ASSET_LIST_COLUMNS
from app.models.asset import Asset, AssetType, Liveness
from app.models.schedule import AssetToolSchedule
from app.models.tool import ToolConfig
from app.services import asset_service, settings_service, tool_service
from app.services.ioc_export import csv_safe
from app.services.lifecycle_service import STATUS_LABELS
from app.tools import TOOLS

# Tope de filas de una exportación (de 2.000 en 2.000, como la lista).
EXPORT_MAX = 100_000
_BATCH = 2_000

# Las mismas etiquetas que `ASSET_TYPE_META` de `assetTypes.ts`.
TYPE_LABELS = {
    AssetType.DOMAIN: "Dominio",
    AssetType.URL: "URL",
    AssetType.IP: "Dirección IP",
    AssetType.SOCIAL_PROFILE: "Perfil de RRSS",
    AssetType.SOCIAL_POST: "Publicación de RRSS",
    AssetType.MOBILE_APP: "App móvil",
    AssetType.EMAIL: "Correo electrónico",
    AssetType.PHONE: "Teléfono / mensajería",
    AssetType.MARKETPLACE_LISTING: "Anuncio en marketplace",
    AssetType.OTHER: "Otro",
}
# Tipos cuyo valor se exporta defanged (como en la lista; `defang` de `assetTypes.ts`).
_DEFANGED = {AssetType.DOMAIN, AssetType.URL, AssetType.IP, AssetType.EMAIL}
LIVENESS_LABELS = {
    Liveness.ONLINE.value: "En línea",
    Liveness.OFFLINE.value: "Fuera de línea",
    Liveness.UNKNOWN.value: "No se pudo comprobar",
}

HEADERS = {
    "number": "ID",
    "periodic": "Periódicas",
    "type": "Tipo",
    "value": "Valor",
    "status": "Estado",
    "alert": "Aviso",
    "liveness": "En línea",
    "platform": "Plataforma",
    "client": "Cliente",
    "ticket": "Ticket",
    "detected_at": "Detección (UTC)",
    "requested_at": "Solicitado (UTC)",
    "taken_down_at": "Retirado (UTC)",
    "whois_created_at": "WHOIS (UTC)",
    "created_at": "Alta (UTC)",
}
# Una columna nueva de la lista necesita su cabecera aquí.
assert set(HEADERS) == set(ASSET_LIST_COLUMNS)

_URL = re.compile(r"^([a-z][a-z0-9+.-]*)://([^/?#]*)(.*)$", re.IGNORECASE)


def defang(value: str) -> str:
    """Como `defang` de `lib/utils.ts`: `hxxps://ejemplo[.]com/…`, `ejemplo[.]com`, `a[@]b[.]c`."""
    match = _URL.match(value)
    if match:
        scheme, host, rest = match.groups()
        scheme = re.sub(r"^http", "hxxp", scheme, flags=re.IGNORECASE)
        return f"{scheme}://{host.replace('.', '[.]')}{rest}"
    return value.replace(".", "[.]").replace("@", "[@]", 1)


def _date(value: datetime | None) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S") if value else ""


def alert_label(asset: Asset) -> str:
    """Columna «Aviso» (`statusAlert` de `assetColumns.ts`)."""
    if asset.status_suggestion is not None:
        if asset.status_suggestion.value == "taken_down":
            return "Posible caída"
        return f"Sugiere {STATUS_LABELS[asset.status_suggestion]}"
    if asset.status.value == "reactivated":
        return "Vuelve tras retirada"
    return ""


class _Periodic:
    """Columna «Periódicas»: en marcha, en pausa y apagadas, con el nombre de cada herramienta
    (mismo criterio que `assetPeriodic` de la UI y que `schedule_due`)."""

    def __init__(self, configs: dict[str, ToolConfig], direct_egress: bool) -> None:
        self.configs = configs
        self.direct_egress = direct_egress

    def _paused(self, asset: Asset, row: AssetToolSchedule) -> bool:
        tool, config = TOOLS.get(row.tool_key), self.configs.get(row.tool_key)
        if asset.status.value == "discarded" or tool is None or config is None:
            return True
        return not config.enabled or not tool_service.auto_allowed(
            tool, config, row.allow_direct, self.direct_egress
        )

    def __call__(self, asset: Asset) -> str:
        groups: dict[str, list[str]] = {"En marcha": [], "En pausa": [], "Apagadas": []}
        for row in asset.schedules:
            if row.interval_hours is None:  # Desactivada en el activo.
                continue
            name = TOOLS[row.tool_key].name if row.tool_key in TOOLS else row.tool_key
            key = (
                "Apagadas"
                if row.stopped_at
                else "En pausa"
                if self._paused(asset, row)
                else "En marcha"
            )
            groups[key].append(name)
        return "; ".join(f"{k}: {', '.join(v)}" for k, v in groups.items() if v)


def _cells(periodic: Callable[[Asset], str]) -> dict[str, Callable[[Asset], Any]]:
    return {
        "number": lambda a: a.number,
        "periodic": periodic,
        "type": lambda a: TYPE_LABELS.get(a.type, a.type.value),
        "value": lambda a: csv_safe(defang(a.value) if a.type in _DEFANGED else a.value),
        "status": lambda a: STATUS_LABELS[a.status],
        "alert": alert_label,
        "liveness": lambda a: LIVENESS_LABELS.get(a.liveness_state or "", "Sin comprobar"),
        "platform": lambda a: csv_safe(a.platform or ""),
        "client": lambda a: csv_safe(a.client.name) if a.client else "",
        "ticket": lambda a: csv_safe(a.ticket or ""),
        "detected_at": lambda a: _date(a.detected_at),
        "requested_at": lambda a: _date(a.requested_at),
        "taken_down_at": lambda a: _date(a.taken_down_at),
        "whois_created_at": lambda a: _date(a.whois_created_at),
        "created_at": lambda a: _date(a.created_at),
    }


def to_csv(
    assets: Sequence[Asset], columns: Sequence[str], periodic: Callable[[Asset], str]
) -> str:
    cells = _cells(periodic)
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow([HEADERS[c] for c in columns])
    for asset in assets:
        writer.writerow([cells[c](asset) for c in columns])
    # BOM: Excel lo necesita para leer el UTF-8 (tildes, IDN) correctamente.
    return "\ufeff" + out.getvalue()


async def export_csv(
    db: AsyncSession,
    columns: Sequence[str],
    *,
    sort: str = "created_at",
    order: str = "desc",
    scope: ClientScope = FULL,
    **filters: Any,
) -> tuple[int, str]:
    """CSV de los activos filtrados (como `list_assets`), hasta EXPORT_MAX. Devuelve cuántos
    salen y el contenido."""
    assets: list[Asset] = []
    while len(assets) < EXPORT_MAX:
        _, page = await asset_service.list_assets(
            db,
            sort=sort,
            order=order,
            limit=min(_BATCH, EXPORT_MAX - len(assets)),
            offset=len(assets),
            scope=scope,
            **filters,
        )
        assets.extend(page)
        if len(page) < _BATCH:
            break
    periodic = _Periodic(
        await tool_service.get_configs(db), await settings_service.direct_egress_allowed(db)
    )
    return len(assets), to_csv(assets, columns, periodic)
