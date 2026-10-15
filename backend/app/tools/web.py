"""Webs del dominio y sus subdominios: comprueba si hay una web detrás de cada host (https y, si
falla, http, siguiendo redirecciones) y la captura. No recorre directorios.

Cada visita la hace un contenedor efímero y aislado que crea el lanzador (capture/launcher); el
worker nunca se conecta a los sitios. Los hosts son el dominio más los subdominios que ya tenga
el activo (no se lanza la herramienta de subdominios).

En URLs se captura la propia URL (no la raíz de su host) y se guarda como la web del host de la
URL (`path` nulo), con su análisis de phishing y su certificado.
"""

from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx

from app.core.config import settings as app_settings
from app.models.asset import AssetType
from app.tools import phishing
from app.tools.base import AssetSnapshot, DefaultConfig, Tool, ToolError, ToolResult, ToolSetting
from app.tools.domains import in_domains, registrable_domain, target_host

# Capturas en paralelo (cada una es un contenedor con Chromium: ~1 GB de RAM como máximo).
CONCURRENCY = 2
# Margen sobre el tiempo máximo que el lanzador da a cada contenedor.
LAUNCHER_TIMEOUT = httpx.Timeout(150.0, connect=10.0)


def _capture(
    client: httpx.Client, host: str, egress: dict[str, Any], target: str | None = None
) -> dict[str, Any]:
    """Visita el host (https y, si falla, http) o, con `target`, una URL concreta."""
    body = {
        **({"target": target} if target else {"host": host}),
        "proxy": egress.get("proxy"),
        "net": egress.get("net"),
    }
    try:
        res = client.post(f"{app_settings.capture_launcher_url}/capture", json=body)
    except httpx.HTTPError as e:
        return {
            "host": host,
            "reachable": False,
            "error": f"Lanzador no disponible: {e}",
            "launcher_error": True,
        }
    try:
        data = res.json()
    except ValueError:
        data = {}
    if res.status_code != 200:
        return {
            "host": host,
            "reachable": False,
            "error": data.get("error") or f"El lanzador respondió HTTP {res.status_code}",
            "launcher_error": True,
        }
    data["host"] = host
    return data


def _tls_summary(tls: dict[str, Any] | None, domain: str) -> dict[str, Any] | None:
    """Certificado del host con sus «dominios hermanos»: los SAN de otros dominios registrados
    distintos del del activo (un mismo certificado para varios dominios del mismo kit)."""
    if not tls:
        return None
    own = registrable_domain(domain)
    foreign = sorted(
        {
            s.removeprefix("*.")
            for s in tls.get("sans") or []
            if registrable_domain(s.removeprefix("*.")) != own
        }
    )
    return {**tls, "foreign_sans": foreign}


class WebTool(Tool):
    key = "web"
    name = "Webs y capturas"
    description = (
        "Comprueba si hay una web detrás del dominio y de sus subdominios conocidos (sin recorrer "
        "directorios), registra las redirecciones y hace una captura en un contenedor aislado que "
        "se destruye tras cada visita. Señala qué webs han cambiado desde la captura anterior. "
        "En URLs, captura la propia URL."
    )
    asset_types = frozenset({AssetType.DOMAIN, AssetType.URL})
    writes = ("websites",)
    supports_vps = True
    needs_legit_domains = True
    legit_domains_usage = (
        "No muestra como dominios hermanos del certificado TLS los dominios legítimos, ni los "
        "propone como IOC. Si la web es de un dominio legítimo, oculta todos sus hermanos."
    )
    default_config = DefaultConfig(enabled=True)
    settings_schema = (
        ToolSetting(
            key="max_hosts",
            label="Máximo de hosts por ejecución",
            default=50,
            minimum=1,
            maximum=500,
            help="El dominio va siempre primero; después, los subdominios por orden alfabético.",
        ),
    )

    def run(
        self, asset: AssetSnapshot, settings: dict[str, Any], params: dict[str, Any]
    ) -> ToolResult:
        egress = params.get("egress") or {}
        legit = params.get("legit_domains") or []
        if asset.type == AssetType.URL:
            return self._capture_url(asset, egress, legit)
        subdomains = sorted(s for s in (asset.subdomains or []) if s != asset.value)
        hosts = [asset.value, *subdomains]
        selected = hosts[: settings["max_hosts"]]

        with (
            httpx.Client(timeout=LAUNCHER_TIMEOUT) as client,
            ThreadPoolExecutor(CONCURRENCY) as pool,
        ):
            results = list(pool.map(lambda h: _capture(client, h, egress), selected))

        if all(r.get("launcher_error") for r in results):
            raise ToolError(results[0].get("error") or "El lanzador de capturas no responde")

        # Análisis de phishing de cada visita (formularios, destinos, indicadores): se guarda con
        # la captura. No crea IOCs; el analista los marca desde la UI.
        for r in results:
            r["analysis"] = phishing.analyze(r.get("analysis"), r.get("final_url"), r["host"])
            r["tls"] = _tls_summary(r.get("tls"), asset.value)

        websites = sorted(r["host"] for r in results if r.get("reachable"))
        output: dict[str, Any] = {
            "hosts_checked": len(selected),
            "with_web": websites,
            "without_web": sorted(r["host"] for r in results if not r.get("reachable")),
        }
        flagged = sorted(
            r["host"] for r in results if r.get("analysis") and r["analysis"]["critical"]
        )
        if flagged:
            output["sensitive_forms"] = flagged
        siblings = sorted(
            {
                s
                for r in results
                if r.get("tls") and not in_domains(r["host"], legit)
                for s in r["tls"].get("foreign_sans", [])
                if not in_domains(s, legit)
            }
        )
        if siblings:
            output["tls_sibling_domains"] = siblings[:50]
        kits = sorted(
            {r["host"] for r in results if r.get("analysis") and r["analysis"]["indicators"]}
        )
        if kits:
            output["kit_indicators"] = kits
        if len(hosts) > len(selected):
            output["partial"] = (
                f"Solo se revisaron {len(selected)} de {len(hosts)} hosts (límite configurable)"
            )
        if asset.subdomains is None:
            output["note"] = "Sin subdominios analizados: solo se revisó el dominio"
        return ToolResult(
            changes={"websites": websites},
            output=output,
            captures=[r for r in results if not r.get("launcher_error")],
        )

    def _capture_url(
        self, asset: AssetSnapshot, egress: dict[str, Any], legit: list[str]
    ) -> ToolResult:
        """Captura de la propia URL, guardada como la web de su host."""
        host = target_host(asset.type, asset.value)
        if not host:
            raise ToolError("La URL no tiene host")
        with httpx.Client(timeout=LAUNCHER_TIMEOUT) as client:
            r = _capture(client, host, egress, target=asset.value)
        if r.get("launcher_error"):
            raise ToolError(r.get("error") or "El lanzador de capturas no responde")
        r["host"] = host
        r["analysis"] = phishing.analyze(r.get("analysis"), r.get("final_url"), host)
        r["tls"] = _tls_summary(r.get("tls"), host)
        reachable = bool(r.get("reachable"))
        output: dict[str, Any] = {
            "url": asset.value,
            "reachable": reachable,
            "http": r.get("status"),
            "final_url": r.get("final_url"),
        }
        if not reachable and r.get("error"):
            output["error"] = r["error"]
        analysis = r.get("analysis") or {}
        if analysis.get("critical"):
            output["sensitive_forms"] = analysis["critical"]
        if analysis.get("indicators"):
            output["kit_indicators"] = len(analysis["indicators"])
        siblings = [
            s
            for s in (r.get("tls") or {}).get("foreign_sans") or []
            if not in_domains(host, legit) and not in_domains(s, legit)
        ]
        if siblings:
            output["tls_sibling_domains"] = siblings[:50]
        return ToolResult(
            changes={"websites": [host] if reachable else []}, output=output, captures=[r]
        )
