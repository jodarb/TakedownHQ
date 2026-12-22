"""Webs del dominio y sus subdominios: comprueba si hay una web detrás de cada host (https y, si
falla, http, siguiendo redirecciones) y la captura. No recorre directorios.

Cada visita la hace un contenedor efímero y aislado que crea el lanzador (capture/launcher); el
worker nunca se conecta a los sitios. Los hosts son el dominio más los subdominios que ya tenga
el activo (no se lanza la herramienta de subdominios).

En URLs se captura la propia URL (no la raíz de su host) y se guarda como la web del host de la
URL (`path` nulo), con su análisis de phishing y su certificado.

Cada web se visita con varios user agents (tools/user_agents.py): el primero da la captura y, de
los demás, se guardan como variantes los que ven un contenido distinto.
"""

from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx

from app.core.config import settings as app_settings
from app.models.asset import AssetType
from app.tools import phishing, user_agents
from app.tools.base import AssetSnapshot, DefaultConfig, Tool, ToolError, ToolResult, ToolSetting
from app.tools.domains import in_domains, registrable_domain, target_host

# Capturas en paralelo (cada una es un contenedor con Chromium: ~1 GB de RAM como máximo).
CONCURRENCY = 2
# Margen sobre el tiempo máximo que el lanzador da a cada contenedor (que crece con cada user
# agent más: CAPTURE_TIMEOUT + CAPTURE_UA_TIMEOUT por cada uno en el lanzador).
LAUNCHER_TIMEOUT_S = 150.0
LAUNCHER_UA_TIMEOUT_S = 75.0


def launcher_timeout(agents: list[dict[str, Any]] | None) -> httpx.Timeout:
    extra = max(len(agents or []) - 1, 0)
    return httpx.Timeout(LAUNCHER_TIMEOUT_S + LAUNCHER_UA_TIMEOUT_S * extra, connect=10.0)


def _capture(
    client: httpx.Client,
    host: str,
    egress: dict[str, Any],
    target: str | None = None,
    agents: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Visita el host (https y, si falla, http) o, con `target`, una URL concreta, con cada user
    agent de `agents` (el primero, el principal)."""
    body = {
        **({"target": target} if target else {"host": host}),
        "proxy": egress.get("proxy"),
        "net": egress.get("net"),
        **({"user_agents": agents} if agents else {}),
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


def finish_capture(cap: dict[str, Any], host: str, domain: str) -> dict[str, Any]:
    """Completa la visita del runner en el worker: análisis de phishing y certificado y, si se rotó
    el user agent, las variantes que ven un contenido distinto (cada una con su análisis)."""
    cap["host"] = host
    cap["analysis"] = phishing.analyze(cap.get("analysis"), cap.get("final_url"), host)
    cap["tls"] = _tls_summary(cap.get("tls"), domain)
    variants = cap.pop("variants", None) or []
    for v in variants:
        v["analysis"] = phishing.analyze(v.get("analysis"), v.get("final_url"), host)
    cap["user_agents_checked"] = [
        label for label in [cap.get("label"), *(v.get("label") for v in variants)] if label
    ]
    cap["ua_variants"] = user_agents.distinct_variants(cap, variants)
    return cap


def reachable_any(cap: dict[str, Any]) -> bool:
    """Responde con el user agent principal o con alguno de los otros."""
    return bool(cap.get("reachable")) or any(v.get("reachable") for v in cap.get("ua_variants") or [])


def variant_labels(cap: dict[str, Any]) -> list[str]:
    return [str(v.get("label")) for v in cap.get("ua_variants") or []]


class WebTool(Tool):
    key = "web"
    name = "Webs y capturas"
    description = (
        "Comprueba si hay una web detrás del dominio y de sus subdominios conocidos (sin recorrer "
        "directorios), registra las redirecciones y hace una captura en un contenedor aislado que "
        "se destruye tras cada visita. Visita cada web con varios user agents (escritorio, "
        "móviles, buscador) y guarda una captura aparte si alguno ve un contenido distinto. "
        "Señala qué webs han cambiado desde la captura anterior. En URLs, captura la propia URL."
    )
    asset_types = frozenset({AssetType.DOMAIN, AssetType.URL})
    writes = ("websites",)
    supports_vps = True
    needs_legit_domains = True
    needs_user_agents = True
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
        agents = params.get("user_agents") or None
        if asset.type == AssetType.URL:
            return self._capture_url(asset, egress, legit, agents)
        subdomains = sorted(s for s in (asset.subdomains or []) if s != asset.value)
        hosts = [asset.value, *subdomains]
        selected = hosts[: settings["max_hosts"]]

        with (
            httpx.Client(timeout=launcher_timeout(agents)) as client,
            ThreadPoolExecutor(CONCURRENCY) as pool,
        ):
            results = list(pool.map(lambda h: _capture(client, h, egress, agents=agents), selected))

        if all(r.get("launcher_error") for r in results):
            raise ToolError(results[0].get("error") or "El lanzador de capturas no responde")

        # Análisis de phishing de cada visita (formularios, destinos, indicadores): se guarda con
        # la captura. No crea IOCs; el analista los marca desde la UI.
        for r in results:
            if not r.get("launcher_error"):
                finish_capture(r, r["host"], asset.value)

        # Una web que solo responde a otro user agent (p. ej. solo a móviles) también es una web.
        websites = sorted(r["host"] for r in results if reachable_any(r))
        output: dict[str, Any] = {
            "hosts_checked": len(selected),
            "with_web": websites,
            "without_web": sorted(r["host"] for r in results if not reachable_any(r)),
        }
        if agents:
            output["user_agents"] = len(agents)
        cloaked = {r["host"]: variant_labels(r) for r in results if r.get("ua_variants")}
        if cloaked:
            output["user_agent_variants"] = cloaked
        flagged = sorted(
            r["host"]
            for r in results
            if any(
                (c.get("analysis") or {}).get("critical") for c in [r, *(r.get("ua_variants") or [])]
            )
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
            {
                r["host"]
                for r in results
                for c in [r, *(r.get("ua_variants") or [])]
                if (c.get("analysis") or {}).get("indicators")
            }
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
        self,
        asset: AssetSnapshot,
        egress: dict[str, Any],
        legit: list[str],
        agents: list[dict[str, Any]] | None,
    ) -> ToolResult:
        """Captura de la propia URL, guardada como la web de su host."""
        host = target_host(asset.type, asset.value)
        if not host:
            raise ToolError("La URL no tiene host")
        with httpx.Client(timeout=launcher_timeout(agents)) as client:
            r = _capture(client, host, egress, target=asset.value, agents=agents)
        if r.get("launcher_error"):
            raise ToolError(r.get("error") or "El lanzador de capturas no responde")
        finish_capture(r, host, host)
        reachable = reachable_any(r)
        output: dict[str, Any] = {
            "url": asset.value,
            "reachable": reachable,
            "http": r.get("status"),
            "final_url": r.get("final_url"),
        }
        if not r.get("reachable") and r.get("error"):
            output["error"] = r["error"]
        if agents:
            output["user_agents"] = len(agents)
        if r.get("ua_variants"):
            output["user_agent_variants"] = variant_labels(r)
        visits = [r, *(r.get("ua_variants") or [])]
        critical = sorted(
            {k for c in visits for k in (c.get("analysis") or {}).get("critical") or []}
        )
        if critical:
            output["sensitive_forms"] = critical
        indicators = sum(len((c.get("analysis") or {}).get("indicators") or []) for c in visits)
        if indicators:
            output["kit_indicators"] = indicators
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
