"""¿Sigue en línea? Comprobación ligera y periódica para cerrar el ciclo de vida del activo.

Mira tres cosas, de la más concluyente a la menos:
1. DNS: si el dominio existe (NXDOMAIN) y tiene direcciones IP (resolvers públicos, no el local).
2. RDAP: si el registro o el registrador lo han suspendido (clientHold, serverHold…).
3. HTTP: si la web (o la URL) sigue sirviendo contenido. Se comprueba en el contenedor aislado
   (POST /check del lanzador), nunca desde el worker, y sin captura de pantalla.

Deja en el activo el estado (online | offline | unknown) y el motivo. La sugerencia de cambio de
estado se calcula al leer el activo (`liveness_suggestion`); con «cambio automático» la herramienta
lo aplica ella misma. La reactivación (retirado que vuelve a estar en línea) se aplica siempre.
"""

from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

import dns.exception
import dns.resolver
import httpx

from app.core.config import settings as app_settings
from app.models.asset import AssetStatus, AssetType, Liveness, liveness_suggestion
from app.tools import rdap
from app.tools.base import AssetSnapshot, DefaultConfig, Tool, ToolError, ToolResult, ToolSetting
from app.tools.domains import is_ip, is_ipv6
from app.tools.hosting import _resolver
from app.tools.whois import fetch_domain

LAUNCHER_TIMEOUT = 150.0
# Estados RDAP (RFC 8056, en minúsculas) que dejan el dominio fuera de servicio.
HOLD_STATUSES = {
    "client hold",
    "server hold",
    "redemption period",
    "pending delete",
    "inactive",
}
# Páginas de «cuenta suspendida» que sirven los hostings con HTTP 200 (cPanel, Plesk…).
SUSPENDED_HINTS = (
    "suspendedpage",
    "account suspended",
    "account has been suspended",
    "website is suspended",
    "site suspended",
    "cuenta suspendida",
    "sitio suspendido",
    "web suspendida",
)


def _dns(host: str) -> tuple[str, str | None]:
    """(«ok» | «nxdomain» | «no_ips» | «error», detalle)."""
    resolver = _resolver()
    found = False
    for rtype in ("A", "AAAA"):
        try:
            resolver.resolve(host, rtype)
            found = True
        except dns.resolver.NXDOMAIN:
            return "nxdomain", None
        except dns.resolver.NoAnswer:
            continue
        except (dns.exception.Timeout, dns.resolver.NoNameservers) as e:
            return "error", str(e)
    return ("ok", None) if found else ("no_ips", None)


def _rdap_status(host: str) -> tuple[list[str] | None, str | None]:
    """(estados RDAP del dominio registrado, error)."""
    try:
        with rdap.client() as client:
            _, _, data = fetch_domain(client, host)
    except ToolError as e:
        return None, str(e)
    return [str(s).lower() for s in data.get("status", [])], None


def _http(target: str, egress: dict[str, Any]) -> dict[str, Any]:
    body = {"target": target, "proxy": egress.get("proxy"), "net": egress.get("net")}
    try:
        with httpx.Client(timeout=LAUNCHER_TIMEOUT) as client:
            res = client.post(f"{app_settings.capture_launcher_url}/check", json=body)
            data = res.json()
    except (httpx.HTTPError, ValueError) as e:
        return {"launcher_error": f"Lanzador no disponible: {e}"}
    if res.status_code != 200:
        return {"launcher_error": data.get("error") or f"El lanzador respondió {res.status_code}"}
    return data


class LivenessTool(Tool):
    key = "liveness"
    name = "¿Sigue en línea?"
    description = (
        "Comprobación ligera y periódica: DNS (existe y resuelve), estado RDAP (suspendido por el "
        "registro o el registrador) y respuesta HTTP en un contenedor aislado. Sugiere «Retirado» "
        "cuando un activo deja de estar en línea y, si uno retirado vuelve, lo pasa a «Reactivado»."
    )
    asset_types = frozenset({AssetType.DOMAIN, AssetType.URL})
    writes = ("liveness_state", "liveness_reason", "liveness_checked_at")
    supports_vps = True
    unlogged = ("liveness_checked_at",)
    default_config = DefaultConfig(
        enabled=True,
        trigger_on_create=True,
        trigger_statuses=(AssetStatus.REQUESTED,),
        # Mientras está solicitado se comprueba cada 6 h si sigue en línea.
        status_intervals=((AssetStatus.REQUESTED, 6),),
    )
    criteria = (
        "Fuera de línea si se cumple cualquiera de estas condiciones: el dominio no existe "
        "(NXDOMAIN) o no tiene IPs; el registro o el registrador lo han suspendido (estado RDAP "
        "client hold, server hold, redemption period, pending delete o inactive); la web no "
        "responde, responde HTTP 400 o superior o muestra una página de cuenta suspendida.",
        "En línea: el dominio resuelve, no está suspendido y la web responde con un código "
        "inferior a 400 (200, redirecciones…).",
        "No se pudo comprobar: falla la resolución DNS o el contenedor de comprobación. No cambia "
        "nada.",
        "URLs cuyo host es una IP: no hay DNS ni RDAP que consultar, así que solo cuenta la "
        "respuesta de la web. Si es una IPv6 y no responde, queda como «No se pudo comprobar» "
        "(la red de captura puede no tener IPv6).",
        "Posible caída: un activo Confirmado, Solicitado o Reactivado que pasa a estar fuera de "
        "línea se marca en la lista y su detalle ofrece pasarlo a «Retirado». El cambio solo se "
        "aplica sin intervención con «Cambiar el estado automáticamente» = 1.",
        "Reactivación: un activo Retirado que vuelve a estar en línea pasa siempre a "
        "«Reactivado», con una nota en el historial, y la lista lo resalta en rojo. Para vigilar "
        "los retirados, activa el disparador «al pasar a Retirado» en modo periódico.",
    )
    settings_schema = (
        ToolSetting(
            key="auto_status",
            label="Cambiar el estado automáticamente",
            default=0,
            minimum=0,
            maximum=1,
            help=(
                "0 = solo sugerir «Retirado» en el detalle del activo; 1 = aplicarlo, con una nota "
                "en el historial. «Reactivado» (un activo retirado que vuelve a estar en línea) se "
                "aplica siempre."
            ),
        ),
    )

    def run(
        self, asset: AssetSnapshot, settings: dict[str, Any], params: dict[str, Any]
    ) -> ToolResult:
        if asset.type == AssetType.URL:
            host = (urlsplit(asset.value).hostname or "").lower()
            target = asset.value
        else:
            host = target = asset.value
        if not host:
            raise ToolError("No se pudo obtener el host del activo")

        offline: list[str] = []
        output: dict[str, Any] = {"target": target}

        if is_ip(host):
            # URL con una IP como host: no hay nombre que resolver ni dominio que consultar en RDAP
            # (resolver «1.2.3.4» como nombre da NXDOMAIN). Decide solo la web.
            dns_state = "ip"
            output["dns"] = dns_state
            output["note"] = "El host es una IP: no aplican DNS ni RDAP; solo se comprueba la web"
        else:
            # 1. DNS
            dns_state, dns_error = _dns(host)
            output["dns"] = dns_state
            if dns_state == "nxdomain":
                offline.append("El dominio no existe (NXDOMAIN)")
            elif dns_state == "no_ips":
                offline.append("El dominio no tiene direcciones IP")
            elif dns_error:
                output["dns_error"] = dns_error

            # 2. RDAP (del dominio registrado; un NXDOMAIN puede ser un dominio ya borrado)
            statuses, rdap_error = _rdap_status(host)
            output["rdap_status"] = statuses
            if rdap_error:
                output["rdap_error"] = rdap_error
            held = sorted(set(statuses or []) & HOLD_STATUSES)
            if held:
                offline.append(f"Suspendido en el registro ({', '.join(held)})")

        # 3. HTTP, solo si resuelve (sin DNS no hay web que comprobar) o si el host es una IP
        online_reason: str | None = None
        if dns_state in ("ok", "ip"):
            http = _http(target, params.get("egress") or {})
            if http.get("launcher_error"):
                output["http_error"] = http["launcher_error"]
            else:
                status, final_url = http.get("status"), http.get("final_url")
                title = (http.get("title") or "").lower()
                output["http"] = {"status": status, "final_url": final_url, "title": http.get("title")}
                if not http.get("reachable") and is_ipv6(host):
                    # La red de captura no tiene IPv6 (Docker no la habilita por defecto): sin
                    # respuesta no se distingue «caída» de «inalcanzable desde aquí». Nunca se da
                    # por fuera de línea, para no sugerir (ni aplicar) «Retirado» por error.
                    output["http_error"] = (
                        "Sin respuesta de una IPv6; la red de captura puede no tener IPv6"
                    )
                elif not http.get("reachable"):
                    offline.append("La web no responde")
                elif any(h in (final_url or "").lower() or h in title for h in SUSPENDED_HINTS):
                    offline.append("La web muestra una página de cuenta suspendida")
                elif status is not None and status >= 400:
                    offline.append(f"La web responde HTTP {status}")
                else:
                    online_reason = f"La web responde HTTP {status}"

        if offline:
            state, reason = Liveness.OFFLINE, " · ".join(offline)
        elif online_reason:
            state, reason = Liveness.ONLINE, online_reason
        else:
            state = Liveness.UNKNOWN
            reason = "No se pudo comprobar: " + " · ".join(
                e for e in (output.get("dns_error"), output.get("http_error")) if e
            )
        output.update(state=state.value, reason=reason)

        suggestion = liveness_suggestion(asset.status, state.value)
        status_change = None
        if suggestion:
            output["suggestion"] = suggestion.value
            # La reactivación se aplica siempre (un activo retirado que vuelve requiere atención
            # inmediata); «Retirado», solo con el cambio automático activado.
            if suggestion == AssetStatus.REACTIVATED or settings.get("auto_status"):
                status_change = (suggestion, f"Automático («{self.name}»): {reason}")

        return ToolResult(
            changes={
                "liveness_state": state.value,
                "liveness_reason": reason,
                "liveness_checked_at": datetime.now(UTC),
            },
            output=output,
            status_change=status_change,
        )
