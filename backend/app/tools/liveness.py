"""¿Sigue en línea? Comprobación ligera y periódica para cerrar el ciclo de vida del activo.

Mira tres cosas, de la más concluyente a la menos:
1. DNS: si el dominio existe (NXDOMAIN) y tiene direcciones IP (resolvers públicos, no el local).
2. RDAP: si el registro o el registrador lo han suspendido (clientHold, serverHold…).
3. HTTP: si la web (o la URL) sigue sirviendo contenido. Se comprueba en el contenedor aislado
   (POST /check del lanzador), nunca desde el worker, y sin captura de pantalla. Si la rotación de
   user agents está activa, prueba uno tras otro (escritorio, móviles…) hasta que alguno ve la web en
   línea: un kit que solo se enseña a móviles sigue en línea aunque el escritorio vea un 404.

Deja en el activo el estado (online | offline | unknown) y el motivo. No decide cambios de estado:
cada ejecución es una observación con sus señales (`signals`) y las reglas del ciclo de vida que
configura el administrador (services/lifecycle_service.py) deciden qué sugerir o aplicar.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

import dns.exception
import dns.resolver
import httpx

from app.core.config import settings as app_settings
from app.models.asset import AssetStatus, AssetType, Liveness
from app.tools import rdap
from app.tools.base import AssetSnapshot, DefaultConfig, Tool, ToolError, ToolResult
from app.tools.domains import is_ip, is_ipv6
from app.tools.hosting import _resolver
from app.tools.web import launcher_timeout
from app.tools.whois import fetch_domain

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


def _http(
    target: str, egress: dict[str, Any], agents: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    """Comprobación ligera en el contenedor aislado. Con `agents`, el runner prueba cada user agent
    por orden y se detiene en el primero que ve la web en línea (`variants`: los demás probados)."""
    body: dict[str, Any] = {"target": target, "proxy": egress.get("proxy"), "net": egress.get("net")}
    if agents:
        body["user_agents"] = agents
    try:
        with httpx.Client(timeout=launcher_timeout(agents)) as client:
            res = client.post(f"{app_settings.capture_launcher_url}/check", json=body)
            data = res.json()
    except (httpx.HTTPError, ValueError) as e:
        return {"launcher_error": f"Lanzador no disponible: {e}"}
    if res.status_code != 200:
        return {"launcher_error": data.get("error") or f"El lanzador respondió {res.status_code}"}
    return data


def _verdict(visit: dict[str, Any], host: str) -> dict[str, Any]:
    """Resultado de una visita: online, offline o unknown, con su motivo."""
    status, final_url = visit.get("status"), visit.get("final_url")
    title = (visit.get("title") or "").lower()
    if not visit.get("reachable") and is_ipv6(host):
        # La red de captura no tiene IPv6 (Docker no la habilita por defecto): sin respuesta no se
        # distingue «caída» de «inalcanzable desde aquí». Nunca se da por fuera de línea, para no
        # sugerir (ni aplicar) «Retirado» por error.
        return {
            "state": "unknown",
            "reason": "Sin respuesta de una IPv6; la red de captura puede no tener IPv6",
        }
    if not visit.get("reachable"):
        return {"state": "offline", "reason": "La web no responde"}
    if any(h in (final_url or "").lower() or h in title for h in SUSPENDED_HINTS):
        return {
            "state": "offline",
            "reason": "La web muestra una página de cuenta suspendida",
            "suspended": True,
        }
    if status is not None and status >= 400:
        return {"state": "offline", "reason": f"La web responde HTTP {status}"}
    return {"state": "online", "reason": f"La web responde HTTP {status}"}


class LivenessTool(Tool):
    key = "liveness"
    name = "¿Sigue en línea?"
    description = (
        "Comprobación ligera y periódica: DNS (existe y resuelve), estado RDAP (suspendido por el "
        "registro o el registrador) y respuesta HTTP en un contenedor aislado. Sus resultados son las "
        "señales que usan las reglas de Configuración → Ciclo de vida para sugerir o aplicar "
        "cambios de estado."
    )
    asset_types = frozenset({AssetType.DOMAIN, AssetType.URL})
    writes = ("liveness_state", "liveness_reason", "liveness_checked_at")
    supports_vps = True
    needs_user_agents = True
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
        "Con la rotación de user agents, la web se prueba con cada uno por orden (escritorio, "
        "móviles, buscador…) hasta que alguno la ve en línea; basta con uno para que siga en "
        "línea. Fuera de línea por la web solo si ninguno la ve. Sin rotación, solo con el "
        "principal.",
        "URLs cuyo host es una IP: no hay DNS ni RDAP que consultar, así que solo cuenta la "
        "respuesta de la web. Si es una IPv6 y no responde, queda como «No se pudo comprobar» "
        "(la red de captura puede no tener IPv6).",
        "Señales para las reglas del ciclo de vida: el resultado (en línea, fuera de línea, no se "
        "pudo comprobar), la respuesta HTTP (2xx, 3xx, 4xx, 5xx o sin respuesta) y su código, el "
        "DNS, la suspensión en el registro (RDAP) y la página de cuenta suspendida.",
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
            agents = params.get("user_agents") or None
            http = _http(target, params.get("egress") or {}, agents)
            if http.get("launcher_error"):
                output["http_error"] = http["launcher_error"]
            else:
                visits = [http, *(http.get("variants") or [])]
                verdicts = [_verdict(v, host) for v in visits]
                # Decide la primera visita en línea; si ninguna lo está, la del principal.
                pick = next((i for i, v in enumerate(verdicts) if v["state"] == "online"), 0)
                visit, verdict = visits[pick], verdicts[pick]
                output["http"] = {
                    "status": visit.get("status"),
                    "final_url": visit.get("final_url"),
                    "title": visit.get("title"),
                    "reachable": bool(visit.get("reachable")),
                    "user_agent": visit.get("label"),
                }
                if agents:
                    output["user_agents"] = len(agents)
                    output["http_by_user_agent"] = [
                        {
                            "label": v.get("label"),
                            "status": v.get("status"),
                            "reachable": bool(v.get("reachable")),
                            "final_url": v.get("final_url"),
                            "state": d["state"],
                            "reason": d["reason"],
                        }
                        for v, d in zip(visits, verdicts, strict=True)
                    ]
                if verdict.get("suspended"):
                    output["suspended"] = True
                if verdict["state"] == "unknown":
                    output["http_error"] = verdict["reason"]
                elif verdict["state"] == "offline":
                    many = len(visits) > 1
                    offline.append(
                        f"{verdict['reason']} (con los {len(visits)} user agents)"
                        if many
                        else verdict["reason"]
                    )
                elif pick:
                    # Solo la ve otro user agent: el principal ve otra cosa (cloaking).
                    output["online_only_with"] = visit.get("label")
                    online_reason = (
                        f"{verdict['reason']} con {visit.get('label')} "
                        f"(con {visits[0].get('label')}: {verdicts[0]['reason']})"
                    )
                else:
                    online_reason = verdict["reason"]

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

        return ToolResult(
            changes={
                "liveness_state": state.value,
                "liveness_reason": reason,
                "liveness_checked_at": datetime.now(UTC),
            },
            output=output,
        )


# --- Señales para las reglas del ciclo de vida -------------------------------------------------
# Cada ejecución correcta de esta herramienta es una observación. `signals` la traduce a valores
# de texto comparables; las reglas (models/lifecycle_rule.py) preguntan «¿la señal X está entre
# estos valores?». Si una señal no se pudo observar (p. ej. no hubo petición HTTP porque el
# dominio no resuelve), vale None y ninguna condición sobre ella se cumple.


@dataclass(frozen=True)
class Signal:
    key: str
    label: str
    # Valores posibles (valor, etiqueta); vacío = lista libre (códigos HTTP).
    values: tuple[tuple[str, str], ...]
    help: str = ""


YES_NO = (("yes", "Sí"), ("no", "No"))
SIGNALS: tuple[Signal, ...] = (
    Signal(
        "liveness",
        "Resultado",
        (
            ("online", "En línea"),
            ("offline", "Fuera de línea"),
            ("unknown", "No se pudo comprobar"),
        ),
        "El resultado global de «¿Sigue en línea?» (ver sus criterios).",
    ),
    Signal(
        "http_class",
        "Respuesta HTTP",
        (
            ("2xx", "2xx"),
            ("3xx", "3xx"),
            ("4xx", "4xx"),
            ("5xx", "5xx"),
            ("none", "Sin respuesta"),
        ),
        "Clase del código de la respuesta final (tras las redirecciones). Sin valor si no se "
        "comprobó la web (el dominio no resuelve).",
    ),
    Signal(
        "http_code",
        "Código HTTP",
        (),
        "Códigos exactos de la respuesta final, p. ej. 404, 410, 451.",
    ),
    Signal(
        "dns",
        "DNS",
        (
            ("ok", "Resuelve"),
            ("nxdomain", "No existe (NXDOMAIN)"),
            ("no_ips", "Sin direcciones IP"),
            ("error", "Error de resolución"),
        ),
        "Sin valor en URLs cuyo host es una IP.",
    ),
    Signal(
        "rdap_hold",
        "Suspendido en el registro (RDAP)",
        YES_NO,
        "client hold, server hold, redemption period, pending delete o inactive.",
    ),
    Signal(
        "suspended_page",
        "Página de cuenta suspendida",
        YES_NO,
        "La web muestra la página de «cuenta suspendida» de un hosting (cPanel, Plesk…).",
    ),
)
SIGNAL_KEYS = frozenset(s.key for s in SIGNALS)


def signals(output: dict[str, Any] | None) -> dict[str, str | None]:
    """Señales de una ejecución (también de las anteriores a las reglas, que no guardaban
    `http.reachable` ni `suspended`)."""
    output = output or {}
    http = output.get("http")
    http_class = http_code = None
    if isinstance(http, dict) and not output.get("http_error"):
        status = http.get("status")
        reachable = http.get("reachable", status is not None)
        if not reachable or status is None:
            http_class = "none"
        else:
            http_class, http_code = f"{int(status) // 100}xx", str(status)
    dns_state = output.get("dns")
    rdap = output.get("rdap_status")
    suspended = output.get("suspended")
    if suspended is None:
        suspended = "página de cuenta suspendida" in str(output.get("reason") or "")
    return {
        "liveness": output.get("state"),
        "http_class": http_class,
        "http_code": http_code,
        "dns": dns_state if dns_state in ("ok", "nxdomain", "no_ips", "error") else None,
        "rdap_hold": (
            None if rdap is None else ("yes" if set(rdap) & HOLD_STATUSES else "no")
        ),
        "suspended_page": None if http_class is None else ("yes" if suspended else "no"),
    }
