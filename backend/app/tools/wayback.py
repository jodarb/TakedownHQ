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

import html
import re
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


# Copias que muestran la página: la web respondió 2xx al guardarla. Las demás (404, 403,
# redirecciones, páginas de error) también están en el índice, pero al abrirlas no se ve la web.
OK_FILTER = "statuscode:2.."


def _status(value: Any) -> int | None:
    return int(value) if isinstance(value, str) and value.isdigit() else None


def _cdx_rows(client: httpx.Client, params: dict[str, Any]) -> list[list[str]]:
    res = client.get(CDX_URL, params=params, timeout=CDX_TIMEOUT)
    if res.status_code != 200:
        raise ToolError(f"La consulta CDX respondió HTTP {res.status_code}")
    rows = res.json() if res.text.strip() else []
    # La primera fila es la cabecera.
    return rows[1:]


def cdx_edge(
    client: httpx.Client, url: str, *, last: bool, ok_only: bool = False
) -> dict[str, Any] | None:
    """Primera (o última) captura de archive.org de `url` exacta, o None si no hay. Con `ok_only`,
    solo las copias en las que la web respondió 2xx (las que muestran la página). Solo la
    coincidencia exacta va ordenada por fecha: con `matchType=domain` o `prefix` el orden es por
    URL, y la primera fila no sería la más antigua."""
    params: dict[str, Any] = {
        "url": url,
        "output": "json",
        "fl": "timestamp,original,statuscode",
        "limit": -1 if last else 1,
    }
    if ok_only:
        params["filter"] = OK_FILTER
    rows = _cdx_rows(client, params)
    if not rows:
        return None
    timestamp, original = rows[-1][0], rows[-1][1]
    return {
        "at": wayback_time(timestamp) or timestamp,
        "url": archived_link(timestamp, original),
        "status": _status(rows[-1][2] if len(rows[-1]) > 2 else None),
    }


def cdx_status(client: httpx.Client, url: str, timestamp: str) -> int | None:
    """Código HTTP con el que archive.org guardó `url` en `timestamp`, o None si aún no está en el
    índice (las copias recién hechas tardan unos minutos) o no lo da."""
    rows = _cdx_rows(
        client,
        {
            "url": url,
            "output": "json",
            "fl": "timestamp,statuscode",
            "from": timestamp,
            "to": timestamp,
        },
    )
    codes = [_status(r[1]) for r in rows if r and r[0] == timestamp and len(r) > 1]
    known = [c for c in codes if c is not None]
    return known[0] if known else None


# Motivos de «Save Page Now» (anónimo: texto de su página de error; SPN2: `status_ext`), en
# español. Se busca el primer patrón que aparece; si ninguno, se deja el texto de archive.org.
_REASONS: tuple[tuple[str, str], ...] = (
    ("cannot resolve host", "el dominio no resuelve desde archive.org (no existe o lo bloquea)"),
    ("invalid-host-resolution", "el dominio no resuelve desde archive.org (no existe o lo bloquea)"),
    ("host-not-found", "el dominio no resuelve desde archive.org"),
    ("blocked-client-ip", "archive.org ha bloqueado las peticiones de este servidor"),
    ("blocked-url", "la URL está en la lista de bloqueo de archive.org"),
    ("blocklist", "la URL está en la lista de bloqueo de archive.org"),
    ("blocking access", "la web no responde o bloquea a archive.org"),
    ("blocked", "la web bloquea a archive.org"),
    ("no-access", "la web no deja entrar a archive.org (acceso denegado)"),
    ("not-found", "la web responde 404 (no existe)"),
    ("live page is not available", "la web no está disponible"),
    ("invalid-ssl-cert", "el certificado TLS de la web no es válido"),
    ("too-many-redirects", "la web redirige demasiadas veces"),
    ("browsing-timeout", "la web tardó demasiado en cargar"),
    ("read-timeout", "la web tardó demasiado en responder"),
    ("gateway-timeout", "la web tardó demasiado en responder"),
    ("timeout", "la web tardó demasiado en responder"),
    ("didn't respond", "la web no responde"),
    ("connection refused", "la web rechaza la conexión"),
    ("cannot-fetch", "archive.org no pudo descargar la web"),
    ("too-many-daily-captures", "archive.org ya ha guardado esta URL demasiadas veces hoy"),
    ("too-many-requests", "archive.org limita las peticiones; prueba más tarde"),
    ("user-session-limit", "archive.org limita las peticiones; prueba más tarde"),
    ("overloaded", "archive.org está saturado; prueba más tarde"),
    ("no-browsers-available", "archive.org está saturado; prueba más tarde"),
    ("service-unavailable", "archive.org no está disponible; prueba más tarde"),
    ("job failed", "archive.org no pudo guardarla (sin más detalle)"),
    ("job-failed", "archive.org no pudo guardarla (sin más detalle)"),
)


def reason(text: str) -> str:
    """Motivo legible de un error de «Save Page Now» a partir de su texto o su código."""
    low = text.lower()
    for pattern, readable in _REASONS:
        if pattern in low:
            return readable
    return text


def _error_message(body: str) -> str | None:
    """Texto de la página de error de «Save Page Now» anónimo (`<h2>Sorry</h2><p>…</p>`)."""
    m = re.search(r"<h2>\s*Sorry\s*</h2>\s*<p>(.*?)</p>", body, re.S | re.I)
    if not m:
        return None
    msg = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", m.group(1)))).strip()
    return msg or None


def _spn_anonymous(client: httpx.Client, url: str) -> dict[str, str]:
    res = client.get(f"{SAVE_URL}/{url}", timeout=SAVE_TIMEOUT, follow_redirects=True)
    if res.status_code >= 400:
        # Con su página de error, el motivo es definitivo (la web no resuelve, bloquea…): no se
        # reintenta. Sin ella (límite de peticiones, archive.org caído), sí.
        msg = _error_message(res.text) if "text/html" in res.headers.get("content-type", "") else None
        if msg:
            raise ToolError(f"No se pudo guardar: {reason(msg)} (HTTP {res.status_code}: {msg})")
        if res.status_code == 429 or res.status_code >= 500:
            raise _Retry(f"archive.org respondió HTTP {res.status_code}")
        raise ToolError(f"No se pudo guardar: archive.org respondió HTTP {res.status_code}")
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
            saved: dict[str, Any] = {
                "archived_url": archived_link(timestamp, data.get("original_url") or url),
                "archived_at": wayback_time(timestamp) or timestamp,
            }
            status_code = data.get("http_status")
            if isinstance(status_code, int):
                saved["archived_status"] = status_code
            return saved
        if data.get("status") == "error":
            ext = data.get("status_ext") or ""
            msg = data.get("message") or ""
            detail = " · ".join(x for x in (ext, msg) if x)
            readable = reason(f"{ext} {msg}") if detail else "archive.org no pudo guardarla"
            raise ToolError(
                f"No se pudo guardar: {readable}{f' ({detail})' if detail != readable else ''}"
            )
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
        except httpx.HTTPError as e:
            last = f"no se pudo conectar con archive.org ({type(e).__name__})"
        if attempt < len(waits):
            time.sleep(waits[attempt])
    raise ToolError(f"No se pudo guardar: {last} (tras {len(waits) + 1} intentos)")


def _check_saved_status(client: httpx.Client, url: str, output: dict[str, Any]) -> None:
    """Código con el que se guardó la copia (SPN2 lo da; si no, CDX). Si la web respondió con
    error, la copia existe pero muestra ese error: se anota en `save_note`."""
    status_code = output.get("archived_status")
    if status_code is None:
        timestamp = str(output.get("archived_url", "")).removeprefix(f"{WAYBACK_WEB}/")
        timestamp = timestamp.split("/", 1)[0]
        if timestamp.isdigit():
            try:
                status_code = cdx_status(client, url, timestamp)
            except (ToolError, httpx.HTTPError, ValueError):
                status_code = None
        output["archived_status"] = status_code
    if status_code is not None and not 200 <= status_code < 300:
        output["save_note"] = (
            f"archive.org la guardó, pero la web respondió HTTP {status_code}: la copia muestra "
            "ese error, no la página"
        )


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
        "Si archive.org limita las peticiones o no responde, reintenta dos veces con espera. Si "
        "dice por qué no puede (la web no resuelve, la bloquea, 404…), no reintenta y lo anota.",
        "Primer y último archivado: de la URL exacta y de la raíz de su host, o de la raíz del "
        "dominio. Solo cuentan las copias en las que la web respondió 2xx: las de 404, 403, "
        "redirecciones o páginas de error no muestran la web.",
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
                    _check_saved_status(client, url, output)
                except (ToolError, httpx.HTTPError) as e:
                    output["saved"] = False
                    output["save_error"] = str(e)
            # En URLs, la propia URL y la raíz de su host; en dominios, la raíz del dominio.
            lookups = [("", url), ("host_", host)] if asset.type == AssetType.URL else [("", host)]
            for prefix, target in lookups:
                try:
                    # Solo las copias que muestran la página (2xx); si no hay, la última de
                    # cualquier tipo para decir qué guardó archive.org.
                    first = cdx_edge(client, target, last=False, ok_only=True)
                    last = cdx_edge(client, target, last=True, ok_only=True) if first else None
                    bad = None if first else cdx_edge(client, target, last=True)
                except (ToolError, httpx.HTTPError, ValueError) as e:
                    errors.append(f"Fechas de archivado de {target}: {e}")
                    continue
                for edge, key in ((first, "first"), (last, "last")):
                    if edge:
                        output[f"{prefix}{key}_archived"] = edge["at"]
                        output[f"{prefix}{key}_archived_url"] = edge["url"]
                        output[f"{prefix}{key}_archived_status"] = edge["status"]
                if not first and bad:
                    code = f"HTTP {bad['status']}" if bad["status"] else "sin código"
                    output[f"{prefix}first_archived"] = (
                        f"Sin copias válidas: la última ({bad['at'][:10]}) guardó un error ({code})"
                    )
                elif not first:
                    output[f"{prefix}first_archived"] = "Nunca archivada"
        # «Save Page Now» a veces responde con error aunque haya guardado la copia: si el archivo
        # tiene una de la URL hecha durante esta ejecución, cuenta como guardada.
        last_at = output.get("last_archived")
        if output.get("saved") is False and isinstance(last_at, str) and last_at >= started:
            output.update(
                saved=True,
                archived_url=output["last_archived_url"],
                archived_at=last_at,
                archived_status=output.get("last_archived_status"),
                save_note="archive.org respondió con error, pero la copia está en el archivo",
            )
            output.pop("save_error", None)
        if not output.get("saved") and not any(k.endswith("archived") for k in output):
            reasons = [r for r in (output.get("save_error"), *errors) if r]
            raise ToolError(" · ".join(reasons) or "archive.org no respondió")
        if errors:
            output["errors"] = errors
        return ToolResult(output=output)
