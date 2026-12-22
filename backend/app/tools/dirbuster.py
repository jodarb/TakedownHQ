"""Descubrimiento de rutas por diccionario («dirbuster»), para dominios y URLs.

Solo se lanza a mano. En dominios se ejecuta sobre las webs ya identificadas (los host alcanzables
de la herramienta «web»); el analista elige cuáles. En URLs se recorre el host y la ruta de la URL.

El sondeo lo hace un contenedor efímero y aislado que crea el lanzador (capture/launcher); el
worker nunca se conecta a los sitios. Las rutas que responden se guardan como «webs nuevas» del
activo (filas de web_captures con `path`): aparecen anidadas bajo su host en el listado de Webs.
El diccionario se edita en Configuración → Herramientas (tool_wordlists); el worker lo pasa en
`params["paths"]`.
"""

from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import urlsplit

import httpx

from app.core.config import settings as app_settings
from app.models.asset import AssetType
from app.tools.base import AssetSnapshot, DefaultConfig, Tool, ToolError, ToolResult, ToolSetting
from app.tools.web import finish_capture, launcher_timeout

CONCURRENCY = 2  # objetivos (host/URL) en paralelo; cada uno es un contenedor
LAUNCHER_TIMEOUT = httpx.Timeout(650.0, connect=10.0)
# Códigos que se destacan como hallazgo en el resumen de la ejecución.
PANEL_HINTS = ("admin", "panel", "cpanel", "login", "wp-admin", "manager", "dashboard")
ARCHIVE_SUFFIXES = (".zip", ".rar", ".tar", ".tar.gz", ".tgz", ".7z", ".sql", ".bak", ".gz")


def _target_host(target: str) -> str:
    if target.startswith(("http://", "https://")):
        return (urlsplit(target).hostname or "").lower().strip(".")
    return target.lower().strip(".")


def _dirb(client: httpx.Client, target: str, body: dict[str, Any], egress: dict[str, Any]) -> dict[str, Any]:
    url = f"{app_settings.capture_launcher_url}/dirb"
    payload = {**body, "target": target, "proxy": egress.get("proxy"), "net": egress.get("net")}
    try:
        res = client.post(url, json=payload)
    except httpx.HTTPError as e:
        return {
            "target": target,
            "found": [],
            "error": f"Lanzador no disponible: {e}",
            "launcher_error": True,
        }
    try:
        data = res.json()
    except ValueError:
        data = {}
    if res.status_code != 200:
        return {
            "target": target,
            "found": [],
            "error": data.get("error") or f"El lanzador respondió HTTP {res.status_code}",
            "launcher_error": True,
        }
    data.setdefault("target", target)
    return data


class DirbusterTool(Tool):
    key = "dirbuster"
    name = "Descubrimiento de rutas"
    description = (
        "Prueba rutas de un diccionario (estilo dirbuster) sobre una web ya identificada, en un "
        "contenedor aislado y con ritmo limitado. Las rutas que responden se añaden como webs "
        "nuevas del activo. Solo se lanza a mano; el diccionario se edita en esta página."
    )
    asset_types = frozenset({AssetType.DOMAIN, AssetType.URL})
    writes = ()
    manual_only = True
    needs_wordlist = True
    # La captura de una ruta descubierta («Capturar») rota el user agent como «Webs y capturas».
    needs_user_agents = True
    supports_vps = True
    default_config = DefaultConfig(enabled=True)
    settings_schema = (
        ToolSetting(
            key="max_requests",
            label="Máximo de rutas por web",
            default=500,
            minimum=1,
            maximum=5000,
            help="Número de rutas del diccionario que se prueban en cada web.",
        ),
        ToolSetting(
            key="concurrency",
            label="Peticiones en paralelo",
            default=8,
            minimum=1,
            maximum=30,
            help="Cuántas rutas se prueban a la vez en cada web (ritmo del escaneo).",
        ),
        ToolSetting(
            key="timeout_ms",
            label="Tiempo máximo por petición (ms)",
            default=8000,
            minimum=1000,
            maximum=30000,
            help="",
        ),
    )

    def run(
        self, asset: AssetSnapshot, settings: dict[str, Any], params: dict[str, Any]
    ) -> ToolResult:
        egress = params.get("egress") or {}
        capture_url = params.get("capture_url")
        if capture_url:
            return self._capture_route(capture_url, egress, params.get("user_agents") or None)
        return self._discover(settings, params, egress)

    def _capture_route(
        self, url: str, egress: dict[str, Any], agents: list[dict[str, Any]] | None
    ) -> ToolResult:
        """Captura completa de una ruta descubierta (pantallazo, análisis de phishing y TLS), bajo
        demanda del analista. Reutiliza el contenedor de captura (lanzador `/capture` con URL)."""
        host = _target_host(url)
        path = urlsplit(url).path or "/"
        body: dict[str, Any] = {
            "target": url,
            "proxy": egress.get("proxy"),
            "net": egress.get("net"),
        }
        if agents:
            body["user_agents"] = agents
        try:
            with httpx.Client(timeout=launcher_timeout(agents)) as client:
                res = client.post(f"{app_settings.capture_launcher_url}/capture", json=body)
            cap = res.json() if res.status_code == 200 else {}
        except (httpx.HTTPError, ValueError) as e:
            raise ToolError(f"El lanzador de capturas no responde: {e}") from e
        if res.status_code != 200 and not cap:
            raise ToolError(f"El lanzador respondió HTTP {res.status_code}")
        finish_capture(cap, host, host)
        cap["path"] = path if path.startswith("/") else f"/{path}"
        output: dict[str, Any] = {
            "captured_route": url,
            "reachable": bool(cap.get("reachable")),
            "status": cap.get("status"),
            "final_url": cap.get("final_url"),
        }
        if cap.get("ua_variants"):
            output["user_agent_variants"] = [v.get("label") for v in cap["ua_variants"]]
        return ToolResult(changes={}, output=output, captures=[cap])

    def _discover(
        self, settings: dict[str, Any], params: dict[str, Any], egress: dict[str, Any]
    ) -> ToolResult:
        paths: list[str] = params.get("paths") or []
        if not paths:
            raise ToolError("El diccionario está vacío: súbelo en Configuración → Herramientas")
        targets: list[str] = [t for t in (params.get("targets") or []) if t]
        if not targets:
            raise ToolError("No se indicó ninguna web sobre la que buscar rutas")

        body = {
            "paths": paths,
            "max_requests": settings["max_requests"],
            "concurrency": settings["concurrency"],
            "timeout_ms": settings["timeout_ms"],
        }
        with (
            httpx.Client(timeout=LAUNCHER_TIMEOUT) as client,
            ThreadPoolExecutor(CONCURRENCY) as pool,
        ):
            results = list(pool.map(lambda t: _dirb(client, t, body, egress), targets))

        if all(r.get("launcher_error") for r in results):
            raise ToolError(results[0].get("error") or "El lanzador de capturas no responde")

        captures: list[dict[str, Any]] = []
        per_target: dict[str, int] = {}
        panels: list[str] = []
        archives: list[str] = []
        errors: list[str] = []
        checked = 0
        for r in results:
            host = _target_host(r["target"])
            checked += int(r.get("checked") or 0)
            if r.get("error"):
                errors.append(f"{r['target']}: {r['error']}")
            found = r.get("found") or []
            per_target[r["target"]] = len(found)
            for hit in found:
                url = hit.get("url") or ""
                path = hit.get("path") or urlsplit(url).path or "/"
                status = hit.get("status")
                location = hit.get("location")
                chain = [{"url": url, "status": status, "via": "http"}]
                if location:
                    chain.append({"url": location, "status": None, "via": "http"})
                captures.append(
                    {
                        "host": host,
                        "path": path if path.startswith("/") else f"/{path}",
                        "reachable": True,
                        "requested_url": url,
                        "final_url": location or url,
                        "status": status,
                        "content_length": hit.get("size"),
                        "content_type": (hit.get("content_type") or "").split(";")[0] or None,
                        "redirect_chain": chain,
                    }
                )
                low = path.lower()
                if status and 200 <= status < 400 and any(h in low for h in PANEL_HINTS):
                    panels.append(url)
                if low.endswith(ARCHIVE_SUFFIXES):
                    archives.append(url)

        total_found = sum(per_target.values())
        output: dict[str, Any] = {
            "webs_scanned": len([r for r in results if not r.get("launcher_error")]),
            "paths_checked": checked,
            "routes_found": total_found,
            "routes": sorted(c["final_url"] for c in captures)[:100],
        }
        if panels:
            output["admin_panels"] = sorted(set(panels))[:50]
        if archives:
            output["archives"] = sorted(set(archives))[:50]
        if errors:
            output["errors"] = errors
        if not total_found and not errors:
            output["note"] = "No respondió ninguna ruta del diccionario"
        return ToolResult(changes={}, output=output, captures=captures)
