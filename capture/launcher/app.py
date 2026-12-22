"""Lanzador de capturas.

API mínima (solo accesible desde la red interna `capture-control`, compartida con el worker):
    POST /capture {"host"|"target", "proxy"?, "net"?, "user_agents"?}  →  captura completa (con
                                                          cada user agent: rotación)
    POST /check   {"target", "proxy"?, "net"?, "user_agents"?}  →  comprobación ligera («¿Sigue en
                                                          línea?»), con cada user agent hasta que
                                                          uno ve la web en línea
    POST /dirb    {"target","paths",...,"proxy"?,"net"?}  →  descubrimiento de rutas
    POST /download {"target","max_bytes","proxy"?}        →  descarga del fichero que sirve una URL
    POST /vps/ensure   {"env": {...}}                     →  levanta (o rehace) el túnel al VPS y
                                                             espera a que esté sano
    GET  /vps/status                                      →  ¿túnel levantado y sano?
    POST /vps/down                                        →  retira el túnel
    POST /whoami       {"proxy"?, "net"?}                 →  IP pública de salida

Por cada captura/sondeo crea un contenedor efímero de la imagen de captura, con configuración
endurecida, espera su resultado y lo destruye. El cliente no elige imagen ni comandos: solo el
objetivo, y (para la salida anónima) el proxy y la red, que decide el backend.

Salida por el VPS: el lanzador levanta el contenedor `takedownhq-vps` con la config que manda el
backend y lo conecta a la red interna `takedownhq-egress` (sin Internet) y a la de salida. Según el
método, es un cliente WireGuard (gluetun) o la pasarela SSH/SOCKS5 (capture/gateway); los dos
sirven el mismo proxy HTTP en :8888. Los contenedores de captura de las herramientas con «Salir por
el VPS» van en la red interna y solo pueden salir por ese proxy: si el túnel cae, el sondeo falla y
no hay fuga de IP (fail-closed).
"""

import base64
import contextlib
import hashlib
import ipaddress
import json
import logging
import os
import re
import signal
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import docker
from docker.errors import DockerException, NotFound
from docker.types import LogConfig

IMAGE = os.environ.get("CAPTURE_IMAGE", "takedownhq-capture-runner:latest")
NETWORK = os.environ.get("SANDBOX_NETWORK", "takedownhq-sandbox")
EGRESS_NETWORK = os.environ.get("EGRESS_NETWORK", "takedownhq-egress")
VPS_UPLINK_NETWORK = os.environ.get("VPS_UPLINK_NETWORK", "takedownhq-sandbox")
GLUETUN_IMAGE = os.environ.get("GLUETUN_IMAGE", "qmcgaw/gluetun:v3.39.1")
# Pasarela SSH/SOCKS5 (capture/gateway): la construye Compose, como la imagen de captura.
GATEWAY_IMAGE = os.environ.get("GATEWAY_IMAGE", "takedownhq-vps-gateway:latest")
# Nombre (y nombre DNS en la red egress) del contenedor de salida: el proxy es http://<nombre>:8888.
VPS_CONTAINER = "takedownhq-vps"
VPS_PROXY = f"http://{VPS_CONTAINER}:8888"
VPS_READY_TIMEOUT = int(os.environ.get("VPS_READY_TIMEOUT", "90"))
# Solo variables de gluetun que tienen sentido para el proveedor «custom» de WireGuard.
VPS_ENV_KEYS = {
    "VPN_SERVICE_PROVIDER",
    "VPN_TYPE",
    "VPN_ENDPOINT_IP",
    "VPN_ENDPOINT_PORT",
    "WIREGUARD_PRIVATE_KEY",
    "WIREGUARD_PUBLIC_KEY",
    "WIREGUARD_PRESHARED_KEY",
    "WIREGUARD_ADDRESSES",
    "WIREGUARD_MTU",
}
# Variables de la pasarela (capture/gateway/gateway.sh), para los modos ssh y socks5.
GATEWAY_ENV_KEYS = {
    "TDHQ_MODE",
    "GW_HOST",
    "GW_PORT",
    "GW_USER",
    "GW_PASSWORD",
    "SSH_PRIVATE_KEY_B64",
    "SSH_KNOWN_HOSTS_B64",
}
SSH_USER_RE = re.compile(r"^[A-Za-z0-9._][A-Za-z0-9._-]{0,63}$")
# Usuario y contraseña del SOCKS5: van a la config de Privoxy (`usuario:contraseña@host:puerto`),
# así que ASCII imprimible sin espacios, comentarios ni separadores.
SOCKS_CRED_RE = re.compile(r"^[!-~]{1,255}$")
SOCKS_CRED_FORBIDDEN = set("@:#\\")
# La pasarela no necesita privilegios: sin capacidades y con el sistema de archivos de solo lectura.
GATEWAY_HARDENING = {
    "read_only": True,
    "tmpfs": {"/tmp": "size=16m"},
    "cap_drop": ["ALL"],
    "security_opt": ["no-new-privileges:true"],
    "mem_limit": "256m",
    "memswap_limit": "256m",
    "pids_limit": 128,
    "init": True,
}
TIMEOUT = int(os.environ.get("CAPTURE_TIMEOUT", "90"))
# Rotación de user agents: tiempo de más por cada user agent tras el primero (una visita completa).
UA_TIMEOUT = int(os.environ.get("CAPTURE_UA_TIMEOUT", "60"))
MAX_USER_AGENTS = 16
UA_LABEL_MAX = 60
UA_MAX = 512
UA_RE = re.compile(r"^[\x20-\x7e]+$")
LABEL_RE = re.compile(r"^[^\x00-\x1f\x7f]+$")
# Con varios user agents, el resultado lleva varias capturas en base64: log propio para que la
# rotación de logs del daemon no lo corte.
CAPTURE_LOG = LogConfig(type="json-file", config={"max-size": "100m", "max-file": "1"})
# Descubrimiento de rutas: puede probar muchas rutas, así que su contenedor vive más tiempo.
DIRB_TIMEOUT = int(os.environ.get("DIRB_TIMEOUT", "600"))
DIRB_MAX_PATHS = 10000
# Contenido descargable: el fichero vuelve en base64 dentro de la línea JSON de stdout.
DOWNLOAD_TIMEOUT = int(os.environ.get("DOWNLOAD_TIMEOUT", "180"))
DOWNLOAD_MAX_BYTES = 100 * 2**20
# Log propio del contenedor de descarga, con sitio para el fichero en base64: si el daemon de
# Docker rota los logs con un tamaño menor, se perdería el resultado.
DOWNLOAD_LOG = LogConfig(type="json-file", config={"max-size": "300m", "max-file": "1"})
HOST_RE = re.compile(r"^(?=.{1,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{2,63}$")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("launcher")
client = docker.from_env()

# Configuración del contenedor de captura. Fija: no depende de la petición (salvo red y proxy).
HARDENING = {
    "user": "pwuser",
    "read_only": True,
    "tmpfs": {"/tmp": "size=256m"},
    "shm_size": "256m",
    "cap_drop": ["ALL"],
    "security_opt": ["no-new-privileges:true"],
    "mem_limit": "1g",
    "memswap_limit": "1g",
    "nano_cpus": 1_000_000_000,
    "pids_limit": 512,
    "environment": {"HOME": "/tmp"},
    "labels": {"takedownhq.role": "capture"},
}


def valid_url_host(host: str) -> bool:
    """Host de una URL: un nombre DNS o una IP literal pública (IPv4 o IPv6). Las IPs se miran con
    `ipaddress` y no con HOST_RE, que según el último octeto aceptaba unas y rechazaba otras. Una IP
    no pública se rechaza aquí; los nombres que resuelven a IPs privadas los bloquea el runner."""
    if HOST_RE.match(host):
        return True
    try:
        return ipaddress.ip_address(host).is_global
    except ValueError:
        return False


def valid_target(target: str) -> bool:
    """Host DNS o URL http(s) sin credenciales, con host DNS o IP pública y sin espacios ni
    controles."""
    if HOST_RE.match(target):
        return True
    if len(target) > 2048 or any(c.isspace() or ord(c) < 32 for c in target):
        return False
    try:
        parts = urlsplit(target)
        host = (parts.hostname or "").lower()
    except ValueError:
        return False
    return (
        parts.scheme in ("http", "https")
        and not parts.username
        and not parts.password
        and valid_url_host(host)
    )


def _valid_proxy(proxy: str | None) -> bool:
    """Sin proxy (salida directa) o el proxy del túnel al VPS; ningún otro."""
    return not proxy or proxy == VPS_PROXY


def _net_of(proxy: str | None) -> str:
    """La red la decide el proxy, no el cliente: con el del VPS, siempre la interna (fail-closed);
    sin proxy, la de salida directa."""
    return EGRESS_NETWORK if proxy else NETWORK


def _run(
    args: list[str], timeout: int, on_fail: dict, net: str, proxy: str | None, **extra
) -> dict:
    """Crea un contenedor de captura endurecido en la red `net`, con `proxy` si se indica, espera su
    resultado (una línea JSON) y lo destruye. `extra`: opciones adicionales del contenedor que no
    relajan el endurecimiento (p. ej. el log del de descarga)."""
    full_args = [*args, "--proxy", proxy] if proxy else list(args)
    container = client.containers.run(
        IMAGE, full_args, detach=True, network=net, **HARDENING, **extra
    )
    try:
        try:
            status = container.wait(timeout=timeout)
        except Exception:  # noqa: BLE001  Tiempo agotado (requests lanza ReadTimeout/ConnectionError).
            container.kill()
            return {**on_fail, "error": f"Tiempo agotado ({timeout} s)"}
        stdout = container.logs(stdout=True, stderr=False).decode("utf-8", "replace").strip()
        if not stdout:
            stderr = container.logs(stdout=False, stderr=True).decode("utf-8", "replace").strip()
            detail = stderr.splitlines()[-1][:300] if stderr else "sin salida"
            code = status.get("StatusCode")
            return {**on_fail, "error": f"El contenedor terminó sin resultado (código {code}): {detail}"}
        try:
            return json.loads(stdout.splitlines()[-1])
        except ValueError:
            return {**on_fail, "error": "El contenedor devolvió un resultado no válido"}
    finally:
        container.remove(force=True)


def valid_user_agents(value: object) -> list[dict] | None:
    """Lista de {label, user_agent, mobile} con texto ASCII imprimible y dentro de los límites; si
    no, None (petición no válida)."""
    if not isinstance(value, list) or not 0 < len(value) <= MAX_USER_AGENTS:
        return None
    result = []
    for item in value:
        if not isinstance(item, dict):
            return None
        label, ua = item.get("label"), item.get("user_agent")
        if not (isinstance(label, str) and isinstance(ua, str)):
            return None
        if not (0 < len(label) <= UA_LABEL_MAX and 0 < len(ua) <= UA_MAX):
            return None
        if not (LABEL_RE.match(label) and UA_RE.match(ua)):
            return None
        result.append({"label": label, "user_agent": ua, "mobile": bool(item.get("mobile"))})
    return result


def capture(
    target: str,
    net: str,
    proxy: str | None,
    light: bool = False,
    user_agents: list[dict] | None = None,
) -> dict:
    args = [target, "--light"] if light else [target]
    timeout = TIMEOUT
    if user_agents:
        encoded = base64.b64encode(json.dumps(user_agents).encode()).decode()
        args += ["--ua-b64", encoded]
        if light:
            args.append("--until-online")
        timeout += UA_TIMEOUT * (len(user_agents) - 1)
    return _run(
        args, timeout, {"host": target, "reachable": False}, net, proxy, log_config=CAPTURE_LOG
    )


def dirb(
    target: str, paths: list[str], max_requests: int, concurrency: int, timeout_ms: int,
    net: str, proxy: str | None,
) -> dict:
    joined = "\n".join(str(p) for p in paths[:DIRB_MAX_PATHS])
    args = [
        "--dirb", target,
        "--paths-b64", base64.b64encode(joined.encode()).decode(),
        "--max", str(max_requests),
        "--concurrency", str(concurrency),
        "--timeout-ms", str(timeout_ms),
    ]
    return _run(args, DIRB_TIMEOUT, {"target": target, "found": []}, net, proxy)


def download(target: str, max_bytes: int, net: str, proxy: str | None) -> dict:
    args = ["--download", target, "--max-bytes", str(max_bytes)]
    return _run(args, DOWNLOAD_TIMEOUT, {"target": target}, net, proxy, log_config=DOWNLOAD_LOG)


def whoami(net: str, proxy: str | None) -> dict:
    return _run(["--whoami"], 40, {"ok": False}, net, proxy)


# --- Túnel al VPS (gluetun) ----------------------------------------------------------------------
_vps_lock = threading.Lock()


def _remove_quietly(name: str) -> None:
    with contextlib.suppress(NotFound):
        client.containers.get(name).remove(force=True)


def _egress_subnet() -> str | None:
    """Subred de la red egress, para permitirla en el firewall de gluetun (tráfico del proxy)."""
    try:
        cfg = client.networks.get(EGRESS_NETWORK).attrs.get("IPAM", {}).get("Config") or []
        return cfg[0].get("Subnet") if cfg else None
    except (DockerException, IndexError, KeyError):
        return None


def _vps_state() -> tuple[str, str | None]:
    """(«missing» | «starting» | «healthy» | «unhealthy» | «stopped», hash de la config)."""
    try:
        container = client.containers.get(VPS_CONTAINER)
    except NotFound:
        return "missing", None
    container.reload()
    state = container.attrs.get("State", {})
    config_hash = container.labels.get("takedownhq.vps-config")
    if not state.get("Running"):
        return "stopped", config_hash
    health = (state.get("Health") or {}).get("Status")
    return {"healthy": "healthy", "unhealthy": "unhealthy"}.get(health, "starting"), config_hash


def _vps_logs(lines: int = 5) -> str:
    """Motivo de que la salida no esté sana: lo que dijo el último healthcheck (la pasarela
    SSH/SOCKS5 explica la causa) o, si no dijo nada, las últimas líneas del log."""
    try:
        container = client.containers.get(VPS_CONTAINER)
        health_log = (container.attrs.get("State", {}).get("Health") or {}).get("Log") or []
        output = (health_log[-1].get("Output") or "").strip() if health_log else ""
        if output and health_log[-1].get("ExitCode") != 0:
            return output.splitlines()[-1][:500]
        raw = container.logs(tail=lines).decode("utf-8", "replace")
    except DockerException:
        return ""
    return " | ".join(line.strip() for line in raw.splitlines() if line.strip())[-500:]


def _gateway_error(env: dict[str, str]) -> str | None:
    """Motivo por el que las variables de la pasarela no son válidas (o None). La pasarela las
    vuelve a comprobar, porque acaban en un fichero de configuración y en la línea de ssh."""
    mode = env.get("TDHQ_MODE")
    host = env.get("GW_HOST", "")
    if mode not in ("ssh", "socks5"):
        return "Método de salida desconocido"
    if not (HOST_RE.match(host.lower()) or _is_ip(host)):
        return "Host no válido"
    if not (env.get("GW_PORT", "").isdigit() and 0 < int(env["GW_PORT"]) < 65536):
        return "Puerto no válido"
    user, password = env.get("GW_USER"), env.get("GW_PASSWORD")
    if mode == "ssh":
        if not user or not SSH_USER_RE.match(user):
            return "Usuario SSH no válido"
        for key in ("SSH_PRIVATE_KEY_B64", "SSH_KNOWN_HOSTS_B64"):
            if not env.get(key):
                return f"Falta {key}"
            try:
                base64.b64decode(env[key], validate=True)
            except ValueError:
                return f"{key} no válido"
        return None
    if password and not user:
        return "Contraseña sin usuario"
    for value in (user, password):
        if value is not None and (
            not SOCKS_CRED_RE.match(value) or SOCKS_CRED_FORBIDDEN & set(value)
        ):
            return "Usuario o contraseña del SOCKS5 no válidos"
    if user and not password:
        return "Falta la contraseña del SOCKS5"
    return None


def _is_ip(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
    except ValueError:
        return False
    return True


def _vps_spec(env_in: dict) -> tuple[dict, dict] | str:
    """(variables, opciones del contenedor) del contenedor de salida según el método, o el motivo
    del rechazo. Solo se admiten las variables conocidas de cada imagen."""
    if env_in.get("TDHQ_MODE"):
        env = {k: str(v) for k, v in env_in.items() if k in GATEWAY_ENV_KEYS and v not in (None, "")}
        error = _gateway_error(env)
        if error:
            return error
        return env, {"image": GATEWAY_IMAGE, **GATEWAY_HARDENING}
    env = {k: str(v) for k, v in env_in.items() if k in VPS_ENV_KEYS and v not in (None, "")}
    if env.get("VPN_SERVICE_PROVIDER") != "custom" or env.get("VPN_TYPE") != "wireguard":
        return "Solo se admite WireGuard genérico, SSH o SOCKS5"
    env.update({"HTTPPROXY": "on", "HTTPPROXY_LISTENING_ADDRESS": ":8888"})
    subnet = _egress_subnet()
    if subnet:
        env["FIREWALL_OUTBOUND_SUBNETS"] = subnet
    return env, {
        "image": GLUETUN_IMAGE,
        "cap_add": ["NET_ADMIN"],
        "devices": ["/dev/net/tun:/dev/net/tun"],
    }


def vps_ensure(env_in: dict) -> dict:
    """Deja el túnel levantado con esta config y sano. Si ya lo está con la misma config no hace
    nada; si la config cambió (también el método) o el contenedor está caído, lo rehace. Espera a
    que el healthcheck de la imagen informe de una salida sana."""
    spec = _vps_spec(env_in)
    if isinstance(spec, str):
        return {"ok": False, "error": spec}
    env, options = spec
    config_hash = hashlib.sha256(
        json.dumps([options["image"], env], sort_keys=True).encode()
    ).hexdigest()
    with _vps_lock:
        state, current_hash = _vps_state()
        if state == "healthy" and current_hash == config_hash:
            return {"ok": True}
        if state in ("missing", "stopped", "unhealthy") or current_hash != config_hash:
            _remove_quietly(VPS_CONTAINER)
            try:
                # Primero en la red con salida (ruta por defecto para el túnel) y luego en la
                # interna, donde los contenedores de captura alcanzan su proxy.
                container = client.containers.run(
                    detach=True,
                    name=VPS_CONTAINER,
                    environment=env,
                    network=VPS_UPLINK_NETWORK,
                    labels={"takedownhq.role": "vps", "takedownhq.vps-config": config_hash},
                    **options,
                )
                client.networks.get(EGRESS_NETWORK).connect(container)
            except DockerException as e:
                log.exception("No se pudo levantar el túnel al VPS")
                _remove_quietly(VPS_CONTAINER)
                return {"ok": False, "error": f"No se pudo levantar el túnel: {e}"}
            log.info("Túnel al VPS creado; esperando a que esté sano")
        deadline = time.monotonic() + VPS_READY_TIMEOUT
        while time.monotonic() < deadline:
            state, _ = _vps_state()
            if state == "healthy":
                return {"ok": True}
            if state in ("missing", "stopped"):
                break
            time.sleep(2)
        detail = _vps_logs()
        return {
            "ok": False,
            "error": f"El túnel no está sano ({state})" + (f": {detail}" if detail else ""),
        }


def vps_status() -> dict:
    state, _ = _vps_state()
    return {"state": state, "healthy": state == "healthy"}


def vps_down() -> dict:
    with _vps_lock:
        _remove_quietly(VPS_CONTAINER)
    return {"ok": True}


class BodyTooLargeError(Exception):
    def __init__(self, limit: int) -> None:
        super().__init__(limit)
        self.limit = limit


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: dict) -> None:
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self, limit: int = 4096) -> dict:
        """Cuerpo JSON de la petición. Si supera `limit`, BodyTooLargeError (413): truncarlo daría
        un JSON roto y un 400 engañoso."""
        length = int(self.headers.get("Content-Length", "0"))
        if length > limit:
            raise BodyTooLargeError(limit)
        return json.loads(self.rfile.read(length) or b"{}")

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send(200, {"status": "ok"})
        elif self.path == "/vps/status":
            self._send(200, vps_status())
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self) -> None:
        routes = {
            "/capture": self._capture,
            "/check": self._check,
            "/dirb": self._dirb,
            "/download": self._download,
            "/vps/ensure": self._vps_ensure,
            "/vps/down": self._vps_down,
            "/whoami": self._whoami,
        }
        handler = routes.get(self.path)
        if handler is None:
            return self._send(404, {"error": "not found"})
        try:
            handler()
        except BodyTooLargeError as e:
            limit = f"{e.limit:,}".replace(",", ".")
            self._send(413, {"error": f"Petición demasiado grande (máximo {limit} bytes)"})

    def _capture(self) -> None:
        try:
            body = self._body(limit=32_768)
            target = str(body.get("target") or body["host"]).strip()
            proxy = body.get("proxy") or None
        except (ValueError, KeyError, TypeError, AttributeError):
            return self._send(400, {"error": "Se espera {\"host\"|\"target\": \"...\"}"})
        user_agents = None
        if body.get("user_agents") is not None:
            user_agents = valid_user_agents(body["user_agents"])
            if user_agents is None:
                return self._send(400, {"error": "Lista de user agents no válida"})
        if HOST_RE.match(target.lower().strip(".")):
            target = target.lower().strip(".")
        elif not valid_target(target):
            return self._send(400, {"error": "Host o URL no válidos"})
        if not _valid_proxy(proxy):
            return self._send(400, {"error": "Proxy no válido"})
        net = _net_of(proxy)
        log.info(
            "Captura de %s (red %s, proxy %s, %d user agents)",
            target, net, bool(proxy), len(user_agents or []) or 1,
        )
        try:
            self._send(200, capture(target, net, proxy, user_agents=user_agents))
        except DockerException as e:
            log.exception("Error de Docker capturando %s", target)
            self._send(502, {"host": target, "reachable": False, "error": f"Error de Docker: {e}"})

    def _check(self) -> None:
        try:
            body = self._body(limit=32_768)
            target = str(body["target"]).strip()
            proxy = body.get("proxy") or None
        except (ValueError, KeyError, TypeError, AttributeError):
            return self._send(400, {"error": "Se espera {\"target\": \"...\"}"})
        user_agents = None
        if body.get("user_agents") is not None:
            user_agents = valid_user_agents(body["user_agents"])
            if user_agents is None:
                return self._send(400, {"error": "Lista de user agents no válida"})
        if HOST_RE.match(target.lower().strip(".")):
            target = target.lower().strip(".")
        elif not valid_target(target):
            return self._send(400, {"error": "Host o URL no válidos"})
        if not _valid_proxy(proxy):
            return self._send(400, {"error": "Proxy no válido"})
        net = _net_of(proxy)
        log.info("Comprobación de %s (red %s, proxy %s)", target, net, bool(proxy))
        try:
            self._send(200, capture(target, net, proxy, light=True, user_agents=user_agents))
        except DockerException as e:
            log.exception("Error de Docker comprobando %s", target)
            self._send(502, {"host": target, "reachable": False, "error": f"Error de Docker: {e}"})

    def _dirb(self) -> None:
        try:
            body = self._body(limit=2_000_000)
            target = str(body["target"]).strip()
            paths = body.get("paths") or []
            max_requests = int(body.get("max_requests", 500))
            concurrency = int(body.get("concurrency", 8))
            timeout_ms = int(body.get("timeout_ms", 8000))
            proxy = body.get("proxy") or None
        except (ValueError, KeyError, TypeError):
            return self._send(400, {"error": 'Se espera {"target": "...", "paths": [...]}'})
        if not isinstance(paths, list):
            return self._send(400, {"error": "«paths» debe ser una lista"})
        if HOST_RE.match(target.lower().strip(".")):
            target = target.lower().strip(".")
        elif not valid_target(target):
            return self._send(400, {"error": "Host o URL no válidos"})
        if not _valid_proxy(proxy):
            return self._send(400, {"error": "Proxy no válido"})
        net = _net_of(proxy)
        log.info("Dirbuster de %s (%d rutas, red %s, proxy %s)", target, len(paths), net, bool(proxy))
        try:
            self._send(200, dirb(target, paths, max_requests, concurrency, timeout_ms, net, proxy))
        except DockerException as e:
            log.exception("Error de Docker en dirbuster de %s", target)
            self._send(502, {"target": target, "found": [], "error": f"Error de Docker: {e}"})

    def _download(self) -> None:
        try:
            body = self._body()
            target = str(body["target"]).strip()
            max_bytes = int(body.get("max_bytes", 25 * 2**20))
            proxy = body.get("proxy") or None
        except (ValueError, KeyError, TypeError):
            return self._send(400, {"error": 'Se espera {"target": "https://..."}'})
        # Solo URLs (no hosts sueltos): se descarga lo que sirve una URL concreta.
        if not target.startswith(("http://", "https://")) or not valid_target(target):
            return self._send(400, {"error": "URL no válida"})
        if not 1 <= max_bytes <= DOWNLOAD_MAX_BYTES:
            return self._send(400, {"error": "Tamaño máximo no válido"})
        if not _valid_proxy(proxy):
            return self._send(400, {"error": "Proxy no válido"})
        net = _net_of(proxy)
        log.info("Descarga de %s (máx. %d B, red %s, proxy %s)", target, max_bytes, net, bool(proxy))
        try:
            self._send(200, download(target, max_bytes, net, proxy))
        except DockerException as e:
            log.exception("Error de Docker descargando %s", target)
            self._send(502, {"target": target, "error": f"Error de Docker: {e}"})

    def _vps_ensure(self) -> None:
        try:
            env = self._body(limit=32768).get("env")
        except ValueError:
            return self._send(400, {"error": "cuerpo no válido"})
        if not isinstance(env, dict):
            return self._send(400, {"error": 'Se espera {"env": {...}}'})
        self._send(200, vps_ensure(env))

    def _vps_down(self) -> None:
        self._send(200, vps_down())

    def _whoami(self) -> None:
        try:
            body = self._body()
            proxy = body.get("proxy") or None
        except ValueError:
            return self._send(400, {"error": "cuerpo no válido"})
        if not _valid_proxy(proxy):
            return self._send(400, {"error": "Proxy no válido"})
        net = _net_of(proxy)
        try:
            self._send(200, whoami(net, proxy))
        except DockerException as e:
            self._send(502, {"ok": False, "error": f"Error de Docker: {e}"})

    def log_message(self, fmt: str, *args) -> None:  # Silenciar el log por petición por defecto.
        return


def _shutdown(*_args) -> None:
    """Al parar el lanzador se retira el túnel: si no, seguiría vivo fuera de Compose y
    `docker compose down` no podría borrar las redes. Se vuelve a levantar bajo demanda."""
    log.info("Parando: se retira el túnel al VPS")
    vps_down()
    sys.exit(0)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, _shutdown)
    log.info("Lanzador de capturas (imagen %s, redes %s / %s)", IMAGE, NETWORK, EGRESS_NETWORK)
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
