"""Reputación: «¿ya está marcado?».

Consulta si el dominio o la URL ya aparece como malicioso en listas y servicios públicos. Nunca
toca al objetivo: solo pregunta a terceros desde el worker.

Fuentes:
- **OpenPhish** (feed de la comunidad): se descarga entero y se guarda en caché unas horas
  (`openphish_cache_hours`); no se consulta por activo.
- **URLhaus** (abuse.ch): URL y host. Necesita `URLHAUS_AUTH_KEY`.
- **Google Safe Browsing** (Lookup API v4). Necesita `GOOGLE_SAFE_BROWSING_KEY`.
- **VirusTotal** (API v3): informe de la URL y del dominio, sin enviar nada a analizar. Necesita
  `VIRUSTOTAL_API_KEY`. La API pública admite 4 consultas por minuto: si se agota, se indica.
- **urlscan.io**: búsqueda de escaneos públicos (sin lanzar ninguno). Con `URLSCAN_API_KEY`, más
  margen.

Las claves se guardan en Configuración → Herramientas o en el .env (`Tool.api_keys`; manda la
de la web) y llegan en `params["api_keys"]`.

Una fuente sin clave no se consulta ni aparece en el resultado; la herramienta sigue con las demás. Una fuente
que falla no hace fallar la ejecución: su resultado es «no se pudo consultar». Si no se pudo
consultar ninguna, la ejecución falla y no se toca el activo.

El resultado va a `reputation` del activo: la lista de servicios en los que aparece, con su
veredicto y desde cuándo. Los motores de VirusTotal que lo marcan van aparte (`engines`): el motor
de vías los usa para no proponer las listas de bloqueo del catálogo donde ya está (p. ej. Netcraft
o Google Safe Browsing).
"""

import base64
import threading
import time
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote, urlsplit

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
from app.tools.domains import is_ip, target_host

HEADERS = {"User-Agent": "TakedownHQ/0.1"}
TIMEOUT = httpx.Timeout(30.0, connect=10.0)

OPENPHISH_FEED = "https://openphish.com/feed.txt"
URLHAUS_API = "https://urlhaus-api.abuse.ch/v1"
SAFE_BROWSING_API = "https://safebrowsing.googleapis.com/v4/threatMatches:find"
VIRUSTOTAL_API = "https://www.virustotal.com/api/v3"
URLSCAN_API = "https://urlscan.io/api/v1/search/"

# Estado de cada fuente en la salida.
LISTED = "listed"  # Aparece como malicioso
CLEAN = "clean"  # Consultada y no aparece
ERROR = "error"  # No se pudo consultar

SOURCE_NAMES = {
    "openphish": "OpenPhish",
    "urlhaus": "URLhaus",
    "safebrowsing": "Google Safe Browsing",
    "virustotal": "VirusTotal",
    "urlscan": "urlscan.io",
}

SAFE_BROWSING_THREATS = {
    "SOCIAL_ENGINEERING": "phishing / ingeniería social",
    "MALWARE": "malware",
    "UNWANTED_SOFTWARE": "software no deseado",
    "POTENTIALLY_HARMFUL_APPLICATION": "aplicación potencialmente dañina",
}

# Categorías de VirusTotal que cuentan como «lo marca».
VT_BAD = {"malicious", "phishing", "malware"}


def _iso(value: datetime | None) -> str | None:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z") if value else None


def _from_epoch(value: Any) -> str | None:
    if not isinstance(value, int | float) or value <= 0:
        return None
    return _iso(datetime.fromtimestamp(value, UTC))


def _from_text(value: Any) -> str | None:
    """Fecha de URLhaus («2024-05-01 10:20:30 UTC») o de urlscan (ISO) a ISO en UTC."""
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip().removesuffix(" UTC").replace(" ", "T")
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return _iso(parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC))


def _normalize_url(url: str) -> str:
    """URL comparable: esquema y host en minúsculas, sin fragmento ni barra final."""
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower().rstrip(".")
    netloc = host + (f":{parts.port}" if parts.port else "")
    path = parts.path.rstrip("/")
    query = f"?{parts.query}" if parts.query else ""
    return f"{parts.scheme.lower()}://{netloc}{path}{query}"


def _host_of(url: str) -> str:
    return (urlsplit(url.strip()).hostname or "").lower().rstrip(".")


def _covers(domain: str, host: str) -> bool:
    return host == domain or host.endswith(f".{domain}")


def _source(key: str, status: str, **extra: Any) -> dict[str, Any]:
    return {"key": key, "name": SOURCE_NAMES[key], "status": status, **extra}


# --- OpenPhish ----------------------------------------------------------------------------

_feed_lock = threading.Lock()
_feed_cache: dict[str, Any] = {"at": 0.0, "urls": None}


def openphish_feed(client: httpx.Client, max_age_hours: int) -> list[str]:
    """Feed de la comunidad de OpenPhish, en caché en el proceso del worker `max_age_hours`."""
    with _feed_lock:
        cached = _feed_cache["urls"]
        if cached is not None and time.monotonic() - _feed_cache["at"] < max_age_hours * 3600:
            return cached
        res = client.get(OPENPHISH_FEED, timeout=TIMEOUT)
        if res.status_code != 200:
            raise ToolError(f"OpenPhish respondió HTTP {res.status_code}")
        urls = [line.strip() for line in res.text.splitlines() if line.strip()]
        _feed_cache.update(at=time.monotonic(), urls=urls)
        return urls


def check_openphish(feed: list[str], asset_type: AssetType, value: str, host: str) -> dict:
    if asset_type == AssetType.URL:
        wanted = _normalize_url(value)
        exact = [u for u in feed if _normalize_url(u) == wanted]
        same_host = [u for u in feed if _host_of(u) == host]
        if exact:
            return _source("openphish", LISTED, verdict="phishing", matches=len(exact))
        if same_host:
            return _source(
                "openphish",
                CLEAN,
                detail=f"La URL no está, pero hay {len(same_host)} URL(s) del mismo host",
                related=same_host[:10],
            )
        return _source("openphish", CLEAN)
    matches = [u for u in feed if _covers(host, _host_of(u))]
    if matches:
        return _source(
            "openphish", LISTED, verdict="phishing", matches=len(matches), urls=matches[:10]
        )
    return _source("openphish", CLEAN)


# --- URLhaus ------------------------------------------------------------------------------


def check_urlhaus(client: httpx.Client, key: str, asset_type: AssetType, value: str, host: str):
    headers = {"Auth-Key": key}
    if asset_type == AssetType.URL:
        res = client.post(f"{URLHAUS_API}/url/", data={"url": value}, headers=headers)
    else:
        res = client.post(f"{URLHAUS_API}/host/", data={"host": host}, headers=headers)
    if res.status_code in (401, 403):
        return _source("urlhaus", ERROR, detail="La clave URLHAUS_AUTH_KEY no es válida")
    if res.status_code != 200:
        return _source("urlhaus", ERROR, detail=f"HTTP {res.status_code}")
    data = res.json()
    status = data.get("query_status")
    if status in ("no_results", "invalid_url", "invalid_host"):
        return _source("urlhaus", CLEAN)
    if status != "ok":
        return _source("urlhaus", ERROR, detail=str(status))
    link = data.get("urlhaus_reference")
    if asset_type == AssetType.URL:
        threat = data.get("threat") or "malware"
        url_status = data.get("url_status")
        return _source(
            "urlhaus",
            LISTED,
            verdict=threat.replace("_", " "),
            since=_from_text(data.get("date_added")),
            detail=f"Estado en URLhaus: {url_status}" if url_status else None,
            link=link,
        )
    count = int(data.get("url_count") or len(data.get("urls") or []))
    return _source(
        "urlhaus",
        LISTED,
        verdict="malware",
        since=_from_text(data.get("firstseen")),
        detail=f"{count} URL(s) maliciosas en el host",
        link=link,
    )


# --- Google Safe Browsing -----------------------------------------------------------------


def check_safebrowsing(
    client: httpx.Client, key: str, asset_type: AssetType, value: str, host: str
):
    urls = [value] if asset_type == AssetType.URL else [f"http://{host}/", f"https://{host}/"]
    body = {
        "client": {"clientId": "takedownhq", "clientVersion": "1.0"},
        "threatInfo": {
            "threatTypes": list(SAFE_BROWSING_THREATS),
            "platformTypes": ["ANY_PLATFORM"],
            "threatEntryTypes": ["URL"],
            "threatEntries": [{"url": u} for u in urls],
        },
    }
    res = client.post(SAFE_BROWSING_API, params={"key": key}, json=body)
    if res.status_code in (400, 403) and "API key" in res.text:
        return _source(
            "safebrowsing", ERROR, detail="La clave GOOGLE_SAFE_BROWSING_KEY no es válida"
        )
    if res.status_code != 200:
        return _source("safebrowsing", ERROR, detail=f"HTTP {res.status_code}")
    matches = res.json().get("matches") or []
    if not matches:
        return _source("safebrowsing", CLEAN)
    threats = sorted({m.get("threatType", "") for m in matches} - {""})
    verdict = ", ".join(SAFE_BROWSING_THREATS.get(t, t.lower()) for t in threats) or "peligroso"
    return _source(
        "safebrowsing",
        LISTED,
        verdict=verdict,
        link=f"https://transparencyreport.google.com/safe-browsing/search?url={quote(value)}",
    )


# --- VirusTotal ---------------------------------------------------------------------------


def _vt_engines(results: dict[str, Any]) -> list[dict[str, str]]:
    return sorted(
        (
            {"engine": name, "result": str(r.get("result") or r.get("category"))}
            for name, r in (results or {}).items()
            if isinstance(r, dict) and r.get("category") in VT_BAD
        ),
        key=lambda e: e["engine"].lower(),
    )


def _vt_report(client: httpx.Client, key: str, path: str) -> dict[str, Any] | str | None:
    """Informe de VirusTotal; None si no lo conoce; un texto si no se pudo consultar."""
    res = client.get(f"{VIRUSTOTAL_API}/{path}", headers={"x-apikey": key})
    if res.status_code == 404:
        return None
    if res.status_code == 401:
        return "La clave VIRUSTOTAL_API_KEY no es válida"
    if res.status_code == 429:
        return "Límite de la API pública alcanzado (4 consultas por minuto); vuelve a lanzarla"
    if res.status_code != 200:
        return f"HTTP {res.status_code}"
    return res.json().get("data", {}).get("attributes", {})


def vt_url_id(url: str) -> str:
    return base64.urlsafe_b64encode(url.encode()).decode().rstrip("=")


def check_virustotal(client: httpx.Client, key: str, asset_type: AssetType, value: str, host: str):
    reports: list[tuple[str, dict[str, Any]]] = []
    errors: list[str] = []
    targets = [("url", f"urls/{vt_url_id(value)}")] if asset_type == AssetType.URL else []
    if not is_ip(host):
        targets.append(("domain", f"domains/{host}"))
    else:
        targets.append(("ip", f"ip_addresses/{host}"))
    for kind, path in targets:
        report = _vt_report(client, key, path)
        if isinstance(report, str):
            errors.append(report)
        elif report is not None:
            reports.append((kind, report))
    if not reports:
        if errors:
            return _source("virustotal", ERROR, detail=errors[0])
        return _source("virustotal", CLEAN, detail="VirusTotal no tiene informe")
    engines: dict[str, dict[str, str]] = {}
    stats_text: list[str] = []
    first: list[str] = []
    labels = {"url": "URL", "domain": "dominio", "ip": "IP"}
    for kind, report in reports:
        stats = report.get("last_analysis_stats") or {}
        bad = int(stats.get("malicious") or 0) + int(stats.get("suspicious") or 0)
        total = sum(int(v or 0) for v in stats.values())
        stats_text.append(f"{labels[kind]}: {bad}/{total} motores")
        for e in _vt_engines(report.get("last_analysis_results") or {}):
            engines.setdefault(e["engine"], e)
        since = _from_epoch(report.get("first_submission_date"))
        if since:
            first.append(since)
    gui = (
        f"https://www.virustotal.com/gui/url/{vt_url_id(value)}"
        if asset_type == AssetType.URL
        else f"https://www.virustotal.com/gui/{'ip-address' if is_ip(host) else 'domain'}/{host}"
    )
    detail = " · ".join(stats_text)
    if errors:
        detail += f" · {errors[0]}"
    if not engines:
        return _source("virustotal", CLEAN, detail=detail, link=gui)
    return _source(
        "virustotal",
        LISTED,
        verdict=f"{len(engines)} motor(es) lo marcan",
        since=min(first) if first else None,
        detail=detail,
        engines=list(engines.values()),
        link=gui,
    )


# --- urlscan.io ---------------------------------------------------------------------------


def check_urlscan(
    client: httpx.Client, key: str | None, asset_type: AssetType, value: str, host: str
):
    if asset_type == AssetType.URL:
        query = f'page.url:"{value}" OR task.url:"{value}"'
    else:
        query = f"domain:{host}"
    headers = {"API-Key": key} if key else {}
    res = client.get(URLSCAN_API, params={"q": query, "size": 100}, headers=headers)
    if res.status_code == 429:
        return _source("urlscan", ERROR, detail="Límite de búsquedas alcanzado; vuelve a lanzarla")
    if res.status_code != 200:
        return _source("urlscan", ERROR, detail=f"HTTP {res.status_code}")
    data = res.json()
    results = data.get("results") or []
    total = int(data.get("total") or len(results))
    link = f"https://urlscan.io/search/#{quote(query)}"
    if not results:
        return _source("urlscan", CLEAN, detail="Sin escaneos públicos", link=link)
    times = sorted(t for t in (_from_text(r.get("task", {}).get("time")) for r in results) if t)
    malicious = [
        r for r in results if ((r.get("verdicts") or {}).get("overall") or {}).get("malicious")
    ]
    # La búsqueda da los más recientes: solo se sabe cuál es el primero si han venido todos.
    complete = total <= len(results)
    detail = f"{total} escaneo(s) público(s)"
    if times:
        detail += (
            f", el primero el {times[0][:10]}"
            if complete
            else f", el más reciente el {times[-1][:10]}"
        )
    if malicious:
        return _source(
            "urlscan",
            LISTED,
            verdict=f"malicioso en {len(malicious)} escaneo(s)",
            since=times[0] if times and complete else None,
            detail=detail,
            link=link,
        )
    return _source("urlscan", CLEAN, detail=detail, link=link)


# --- Herramienta --------------------------------------------------------------------------

STATUS_LABELS = {
    LISTED: "lo marca",
    CLEAN: "no aparece",
    ERROR: "no se pudo consultar",
}


def _summary(source: dict[str, Any]) -> str:
    """Una línea legible por fuente (la tarjeta de la herramienta muestra esto)."""
    parts = [f"{source['name']}: {STATUS_LABELS[source['status']]}"]
    if source.get("verdict"):
        parts.append(str(source["verdict"]))
    if source.get("since"):
        parts.append(f"desde {str(source['since'])[:10]}")
    if source.get("detail"):
        parts.append(str(source["detail"]))
    return " · ".join(parts)


def listings(sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Lo que se guarda en `reputation` del activo: una entrada por fuente que lo marca."""
    out = []
    for s in sources:
        if s["status"] != LISTED:
            continue
        entry = {
            "source": s["key"],
            "name": s["name"],
            "verdict": s.get("verdict"),
            "since": s.get("since"),
            "link": s.get("link"),
            "label": f"{s['name']}: {s.get('verdict') or 'malicioso'}",
        }
        if s.get("engines"):
            entry["engines"] = [e["engine"] for e in s["engines"]]
        out.append(entry)
    return out


def listed_names(reputation: list[dict[str, Any]] | None) -> list[str]:
    """Nombres de los servicios y motores en los que ya aparece (para el motor de vías)."""
    names: list[str] = []
    for entry in reputation or []:
        if entry.get("name"):
            names.append(str(entry["name"]))
        names += [str(e) for e in entry.get("engines") or []]
    return names


class ReputationTool(Tool):
    key = "reputation"
    name = "Reputación"
    description = (
        "Comprueba si el dominio o la URL ya aparece como malicioso en OpenPhish, URLhaus, Google "
        "Safe Browsing, VirusTotal y urlscan.io. No toca al objetivo: solo consulta esos "
        "servicios. Las fuentes que necesitan clave (abajo o en el .env) solo se consultan si la "
        "tienen. "
        "Las listas de bloqueo donde ya aparece no se proponen en las vías de takedown."
    )
    asset_types = frozenset({AssetType.DOMAIN, AssetType.URL})
    writes = ("reputation",)
    # Al registrar y, al pasar a «Solicitado», cada día: así se ve cuándo lo incluyen.
    default_config = DefaultConfig(
        enabled=True,
        trigger_on_create=True,
        trigger_statuses=(AssetStatus.REQUESTED,),
        status_intervals=((AssetStatus.REQUESTED, 24),),
    )
    settings_schema = (
        ToolSetting(
            key="openphish_cache_hours",
            label="Horas que se guarda en caché el feed de OpenPhish",
            default=6,
            minimum=1,
            maximum=48,
            help="El feed se descarga entero; no se consulta por activo.",
        ),
    )
    api_keys = (
        ToolApiKey(
            name="urlhaus",
            label="URLhaus (abuse.ch) · Auth-Key",
            env="URLHAUS_AUTH_KEY",
            help="Gratuita. Sin ella, URLhaus no se consulta.",
            url="https://auth.abuse.ch/",
        ),
        ToolApiKey(
            name="safebrowsing",
            label="Google Safe Browsing · clave de API",
            env="GOOGLE_SAFE_BROWSING_KEY",
            help="Clave de Google Cloud con la Safe Browsing API activada. Solo para uso no "
            "comercial (para uso comercial, Web Risk).",
            url="https://developers.google.com/safe-browsing/v4/get-started",
        ),
        ToolApiKey(
            name="virustotal",
            label="VirusTotal · clave de API",
            env="VIRUSTOTAL_API_KEY",
            help="La pública admite 4 consultas por minuto.",
            url="https://www.virustotal.com/gui/my-apikey",
        ),
        ToolApiKey(
            name="urlscan",
            label="urlscan.io · clave de API",
            env="URLSCAN_API_KEY",
            help="Opcional: la búsqueda funciona sin clave, con menos margen.",
            url="https://urlscan.io/user/profile/",
        ),
    )
    criteria = (
        "OpenPhish: en URLs, la URL exacta (sin barra final ni fragmento); en dominios, cualquier "
        "URL del feed cuyo host sea el dominio o un subdominio suyo.",
        "URLhaus: la URL exacta o, en dominios, el host.",
        "Google Safe Browsing: la URL o, en dominios, http:// y https:// del dominio. No da fecha.",
        "VirusTotal: el informe ya existente de la URL y del dominio (no envía nada a analizar). "
        "Cuenta como marcado si algún motor lo da como malicioso, phishing o malware.",
        "urlscan.io: escaneos públicos de la URL o del dominio; cuenta como marcado si alguno tiene "
        "veredicto malicioso.",
        "Las fuentes sin clave no se consultan ni salen en el resultado. Una que falla no cuenta; si "
        "no se pudo consultar ninguna, la ejecución falla y el activo no cambia.",
    )

    def run(
        self, asset: AssetSnapshot, settings: dict[str, Any], params: dict[str, Any]
    ) -> ToolResult:
        host = target_host(asset.type, asset.value)
        if not host:
            raise ToolError("El activo no tiene host que consultar")
        with httpx.Client(headers=HEADERS, timeout=TIMEOUT, follow_redirects=True) as client:
            sources = check_all(
                client, asset.type, asset.value, host, settings, params.get("api_keys") or {}
            )
        consulted = [s for s in sources if s["status"] in (LISTED, CLEAN)]
        if not consulted:
            reasons = "; ".join(f"{s['name']}: {s.get('detail')}" for s in sources)
            raise ToolError(f"No se pudo consultar ninguna fuente ({reasons})")
        found = listings(sources)
        output: dict[str, Any] = {
            "target": asset.value if asset.type == AssetType.URL else host,
            "listed_in": [f["name"] for f in found] or "Ninguna",
            "sources": sources,
        }
        return ToolResult(changes={"reputation": found}, output=output)


def check_all(
    client: httpx.Client,
    asset_type: AssetType,
    value: str,
    host: str,
    settings: dict[str, Any],
    keys: dict[str, str],
) -> list[dict[str, Any]]:
    """Consulta cada fuente; una que falla da «no se pudo consultar» y no para las demás. `keys`:
    las claves resueltas (`params["api_keys"]`); las fuentes que la necesitan y no la tienen no se
    consultan ni aparecen."""
    sources: list[dict[str, Any]] = []

    def guarded(key: str, fn) -> None:
        try:
            sources.append(fn())
        except (httpx.HTTPError, ToolError, ValueError) as e:
            sources.append(_source(key, ERROR, detail=str(e) or type(e).__name__))

    guarded(
        "openphish",
        lambda: check_openphish(
            openphish_feed(client, settings.get("openphish_cache_hours", 6)),
            asset_type,
            value,
            host,
        ),
    )
    checks = {
        "urlhaus": check_urlhaus,
        "safebrowsing": check_safebrowsing,
        "virustotal": check_virustotal,
    }
    for key, fn in checks.items():
        # Sin clave, la fuente no se consulta ni aparece en el resultado.
        if not keys.get(key):
            continue
        guarded(key, lambda fn=fn, k=keys[key]: fn(client, k, asset_type, value, host))
    guarded(
        "urlscan",
        lambda: check_urlscan(client, keys.get("urlscan"), asset_type, value, host),
    )
    for s in sources:
        s["summary"] = _summary({k: v for k, v in s.items() if v is not None})
    return [{k: v for k, v in s.items() if v is not None} for s in sources]
