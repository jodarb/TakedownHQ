"""Wayback Machine (archive.org), para dominios y URLs.

- **Save Page Now:** pide a archive.org que guarde la página. Quien la visita es archive.org, no
  este servidor. El enlace al archivo, con su fecha, sirve como evidencia externa aunque la web
  caiga. Sin claves usa el «Save Page Now» anónimo; con las claves S3 de archive.org
  (Configuración → Herramientas o `ARCHIVE_ORG_ACCESS_KEY` y `ARCHIVE_ORG_SECRET_KEY` en el .env),
  la API autenticada (SPN2), con más margen. archive.org limita las
  peticiones: se reintenta con espera.
- **Consulta CDX:** fecha del primer y del último archivado (de la URL y de su host, o del dominio
  y sus subdominios), que ayuda a fechar la campaña.

Ojo: lo guardado queda público en archive.org.
"""

import time
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from app.models.asset import AssetStatus, AssetType
from app.tools.base import (
    AssetSnapshot,
    DefaultConfig,
    Tool,
    ToolApiKey,
    ToolError,
    ToolResult,
    ToolSetting,
)
from app.tools.domains import target_host

HEADERS = {"User-Agent": "TakedownHQ/0.1"}
CDX_URL = "https://web.archive.org/cdx/search/cdx"
SAVE_URL = "https://web.archive.org/save"
WAYBACK_WEB = "https://web.archive.org/web"
SAVE_TIMEOUT = httpx.Timeout(150.0, connect=15.0)
CDX_TIMEOUT = httpx.Timeout(60.0, connect=15.0)
# Esperas entre reintentos de «Save Page Now» (429 y 5xx).
SAVE_RETRY_WAITS = (20, 60)
# SPN2: cada cuánto se pregunta por el trabajo y hasta cuándo.
SPN2_POLL_SECONDS = 5
SPN2_MAX_WAIT = 180


def wayback_time(ts: str | None) -> str | None:
    """«20240501102030» → ISO en UTC."""
    if not ts or not ts.isdigit() or len(ts) < 8:
        return None
    ts = ts.ljust(14, "0")[:14]
    try:
        parsed = datetime.strptime(ts, "%Y%m%d%H%M%S").replace(tzinfo=UTC)
    except ValueError:
        return None
    return parsed.isoformat().replace("+00:00", "Z")


def archived_link(timestamp: str, original: str) -> str:
    return f"{WAYBACK_WEB}/{timestamp}/{original}"


def cdx_edge(client: httpx.Client, url: str, *, last: bool) -> dict[str, str] | None:
    """Primera (o última) captura de archive.org de `url` exacta, o None si no hay. Solo la
    coincidencia exacta va ordenada por fecha: con `matchType=domain` o `prefix` el orden es por
    URL, y la primera fila no sería la más antigua."""
    params: dict[str, Any] = {
        "url": url,
        "output": "json",
        "fl": "timestamp,original,statuscode",
        "limit": -1 if last else 1,
    }
    res = client.get(CDX_URL, params=params, timeout=CDX_TIMEOUT)
    if res.status_code != 200:
        raise ToolError(f"La consulta CDX respondió HTTP {res.status_code}")
    rows = res.json() if res.text.strip() else []
    # La primera fila es la cabecera.
    if len(rows) < 2:
        return None
    timestamp, original = rows[-1][0], rows[-1][1]
    return {
        "at": wayback_time(timestamp) or timestamp,
        "url": archived_link(timestamp, original),
    }


def _spn_anonymous(client: httpx.Client, url: str) -> dict[str, str]:
    res = client.get(f"{SAVE_URL}/{url}", timeout=SAVE_TIMEOUT, follow_redirects=True)
    if res.status_code == 429 or res.status_code >= 500:
        raise _Retry(f"archive.org respondió HTTP {res.status_code}")
    if res.status_code >= 400:
        raise ToolError(f"archive.org no pudo guardarla (HTTP {res.status_code})")
    location = res.headers.get("content-location") or ""
    final = str(res.url)
    path = location if location.startswith("/web/") else final.split("web.archive.org", 1)[-1]
    if not path.startswith("/web/"):
        error = res.headers.get("x-archive-wayback-runtime-error")
        raise ToolError(f"archive.org no devolvió el archivo{f' ({error})' if error else ''}")
    timestamp = path.split("/")[2]
    return {
        "archived_url": f"https://web.archive.org{path}",
        "archived_at": wayback_time(timestamp) or timestamp,
    }


def _spn2(client: httpx.Client, url: str, access: str, secret: str) -> dict[str, str]:
    headers = {"Accept": "application/json", "Authorization": f"LOW {access}:{secret}"}
    res = client.post(SAVE_URL, data={"url": url}, headers=headers, timeout=SAVE_TIMEOUT)
    if res.status_code in (401, 403):
        raise ToolError("Las claves de archive.org no son válidas")
    if res.status_code == 429 or res.status_code >= 500:
        raise _Retry(f"archive.org respondió HTTP {res.status_code}")
    if res.status_code != 200:
        raise ToolError(f"archive.org respondió HTTP {res.status_code}")
    job = res.json()
    job_id = job.get("job_id")
    if not job_id:
        raise ToolError(job.get("message") or "archive.org no aceptó la petición")
    waited = 0
    while waited < SPN2_MAX_WAIT:
        time.sleep(SPN2_POLL_SECONDS)
        waited += SPN2_POLL_SECONDS
        status = client.get(f"{SAVE_URL}/status/{job_id}", headers=headers, timeout=CDX_TIMEOUT)
        if status.status_code != 200:
            continue
        data = status.json()
        if data.get("status") == "success":
            timestamp = data.get("timestamp", "")
            return {
                "archived_url": archived_link(timestamp, data.get("original_url") or url),
                "archived_at": wayback_time(timestamp) or timestamp,
            }
        if data.get("status") == "error":
            raise ToolError(data.get("message") or data.get("status_ext") or "archive.org falló")
    raise ToolError("archive.org no terminó de guardarla a tiempo")


class _Retry(Exception):
    """Fallo pasajero de «Save Page Now» (límite de peticiones o error del servidor)."""


def save_page(
    client: httpx.Client,
    url: str,
    keys: dict[str, str] | None = None,
    waits: tuple[int, ...] = SAVE_RETRY_WAITS,
):
    """Guarda `url` en archive.org, con reintentos. Devuelve {archived_url, archived_at}. Con las
    dos claves de `keys` (access y secret), SPN2; si no, el anónimo."""
    access, secret = (keys or {}).get("access"), (keys or {}).get("secret")
    last = ""
    for attempt in range(len(waits) + 1):
        try:
            if access and secret:
                return _spn2(client, url, access, secret)
            return _spn_anonymous(client, url)
        except _Retry as e:
            last = str(e)
        except httpx.TimeoutException:
            last = "archive.org tardó demasiado en responder"
        if attempt < len(waits):
            time.sleep(waits[attempt])
    raise ToolError(f"{last} (tras {len(waits) + 1} intentos)")


class WaybackTool(Tool):
    key = "wayback"
    name = "Wayback Machine"
    description = (
        "Guarda la página en archive.org («Save Page Now»: quien la visita es archive.org, no tu "
        "servidor) y deja el enlace al archivo con su fecha como evidencia externa. Consulta "
        "además cuándo se archivó por primera vez, que ayuda a fechar la campaña. Lo guardado "
        "queda público en archive.org."
    )
    asset_types = frozenset({AssetType.DOMAIN, AssetType.URL})
    # Al pasar a «Confirmado»: ya se sabe que es malicioso y conviene una copia externa.
    default_config = DefaultConfig(enabled=True, trigger_statuses=(AssetStatus.CONFIRMED,))
    settings_schema = (
        ToolSetting(
            key="save_page",
            label="Guardar la página en archive.org (1 = sí, 0 = solo consultar fechas)",
            default=1,
            minimum=0,
            maximum=1,
            help="Con 0 solo consulta las fechas de archivado, sin pedir una copia nueva.",
        ),
    )
    api_keys = (
        ToolApiKey(
            name="access",
            label="archive.org · clave de acceso S3",
            env="ARCHIVE_ORG_ACCESS_KEY",
            help="Opcional, con la secreta: «Save Page Now» autenticado, con más margen. Sin "
            "ellas, el anónimo.",
            url="https://archive.org/account/s3.php",
        ),
        ToolApiKey(
            name="secret",
            label="archive.org · clave secreta S3",
            env="ARCHIVE_ORG_SECRET_KEY",
            url="https://archive.org/account/s3.php",
        ),
    )
    criteria = (
        "En URLs guarda la propia URL; en dominios, https://dominio/.",
        "Sin claves usa «Save Page Now» anónimo; con las dos claves S3 de archive.org, la API "
        "autenticada.",
        "Si archive.org limita las peticiones o falla, reintenta dos veces con espera.",
        "Primer y último archivado: de la URL exacta y de la raíz de su host, o de la raíz del "
        "dominio.",
        "Si no se puede guardar, la ejecución sigue con las fechas; falla solo si no se obtiene "
        "nada.",
    )

    def run(
        self, asset: AssetSnapshot, settings: dict[str, Any], params: dict[str, Any]
    ) -> ToolResult:
        host = target_host(asset.type, asset.value)
        if not host:
            raise ToolError("El activo no tiene host")
        url = asset.value if asset.type == AssetType.URL else f"https://{host}/"
        output: dict[str, Any] = {"target": url}
        errors: list[str] = []
        # Con un minuto de margen por si el reloj de archive.org va algo por detrás.
        started = (
            (datetime.now(UTC) - timedelta(minutes=1))
            .replace(microsecond=0)
            .isoformat()
            .replace("+00:00", "Z")
        )
        with httpx.Client(headers=HEADERS) as client:
            if settings.get("save_page", 1):
                try:
                    output.update(save_page(client, url, params.get("api_keys")))
                    output["saved"] = True
                except (ToolError, httpx.HTTPError) as e:
                    output["saved"] = False
                    output["save_error"] = str(e)
                    errors.append(str(e))
            # En URLs, la propia URL y la raíz de su host; en dominios, la raíz del dominio.
            lookups = [("", url), ("host_", host)] if asset.type == AssetType.URL else [("", host)]
            for prefix, target in lookups:
                try:
                    first = cdx_edge(client, target, last=False)
                    last = cdx_edge(client, target, last=True) if first else None
                except (ToolError, httpx.HTTPError, ValueError) as e:
                    errors.append(f"CDX: {e}")
                    continue
                if first:
                    output[f"{prefix}first_archived"] = first["at"]
                    output[f"{prefix}first_archived_url"] = first["url"]
                if last:
                    output[f"{prefix}last_archived"] = last["at"]
                    output[f"{prefix}last_archived_url"] = last["url"]
                if not first:
                    output[f"{prefix}first_archived"] = "Nunca archivada"
        # «Save Page Now» a veces responde con error aunque haya guardado la copia: si el archivo
        # tiene una de la URL hecha durante esta ejecución, cuenta como guardada.
        last_at = output.get("last_archived")
        if output.get("saved") is False and isinstance(last_at, str) and last_at >= started:
            output.update(
                saved=True,
                archived_url=output["last_archived_url"],
                archived_at=last_at,
                save_note="archive.org respondió con error, pero la copia está en el archivo",
            )
            output.pop("save_error", None)
            errors = [e for e in errors if not e.startswith("archive.org")]
        if not output.get("saved") and not any(k.endswith("archived") for k in output):
            raise ToolError(" · ".join(errors) or "archive.org no respondió")
        if errors:
            output["errors"] = errors
        return ToolResult(output=output)
