"""Lanzador de capturas.

API mínima (solo accesible desde la red interna `capture-control`, compartida con el worker):
    POST /capture {"host": "ejemplo.com"}  →  resultado JSON del contenedor de captura
    POST /check {"target": "ejemplo.com" | "https://ejemplo.com/ruta"}  →  comprobación ligera
        (sin captura de pantalla), para la herramienta «¿Sigue en línea?»

Por cada petición crea un contenedor efímero de la imagen de captura, con una configuración fija
y endurecida, espera su resultado y lo destruye. El cliente no puede elegir imagen, comandos,
volúmenes ni red: solo el host (validado como nombre DNS) o una URL http(s) con un host válido.
"""

import json
import logging
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import docker
from docker.errors import DockerException

IMAGE = os.environ.get("CAPTURE_IMAGE", "takedownhq-capture-runner:latest")
NETWORK = os.environ.get("SANDBOX_NETWORK", "takedownhq-sandbox")
TIMEOUT = int(os.environ.get("CAPTURE_TIMEOUT", "90"))
HOST_RE = re.compile(r"^(?=.{1,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{2,63}$")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("launcher")
client = docker.from_env()

# Configuración del contenedor de captura. Fija: no depende de la petición.
HARDENING = {
    "network": NETWORK,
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


def valid_target(target: str) -> bool:
    """Host DNS o URL http(s) sin credenciales, con host DNS y sin espacios ni controles."""
    if HOST_RE.match(target):
        return True
    if len(target) > 2048 or any(c.isspace() or ord(c) < 32 for c in target):
        return False
    try:
        parts = urlsplit(target)
    except ValueError:
        return False
    return (
        parts.scheme in ("http", "https")
        and not parts.username
        and not parts.password
        and bool(HOST_RE.match((parts.hostname or "").lower()))
    )


def capture(host: str, light: bool = False) -> dict:
    args = [host, "--light"] if light else [host]
    container = client.containers.run(IMAGE, args, detach=True, **HARDENING)
    try:
        try:
            status = container.wait(timeout=TIMEOUT)
        except Exception:  # Tiempo agotado (requests lanza ReadTimeout/ConnectionError).
            container.kill()
            return {"host": host, "reachable": False, "error": f"Tiempo agotado ({TIMEOUT} s)"}
        stdout = container.logs(stdout=True, stderr=False).decode("utf-8", "replace").strip()
        if not stdout:
            stderr = container.logs(stdout=False, stderr=True).decode("utf-8", "replace").strip()
            detail = stderr.splitlines()[-1][:300] if stderr else "sin salida"
            code = status.get("StatusCode")
            return {
                "host": host,
                "reachable": False,
                "error": f"El contenedor terminó sin resultado (código {code}): {detail}",
            }
        return json.loads(stdout.splitlines()[-1])
    finally:
        container.remove(force=True)


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: dict) -> None:
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send(200, {"status": "ok"})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self) -> None:
        if self.path == "/check":
            return self._check()
        if self.path != "/capture":
            return self._send(404, {"error": "not found"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            host = str(json.loads(self.rfile.read(min(length, 4096)))["host"]).lower().strip(".")
        except (ValueError, KeyError, TypeError):
            return self._send(400, {"error": "Se espera {\"host\": \"...\"}"})
        if not HOST_RE.match(host):
            return self._send(400, {"error": "Host no válido"})
        log.info("Captura de %s", host)
        try:
            self._send(200, capture(host))
        except DockerException as e:
            log.exception("Error de Docker capturando %s", host)
            self._send(502, {"host": host, "reachable": False, "error": f"Error de Docker: {e}"})

    def _check(self) -> None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
            target = str(json.loads(self.rfile.read(min(length, 4096)))["target"]).strip()
        except (ValueError, KeyError, TypeError):
            return self._send(400, {"error": "Se espera {\"target\": \"...\"}"})
        if not HOST_RE.match(target.lower().strip(".")):
            if not valid_target(target):
                return self._send(400, {"error": "Host o URL no válidos"})
        else:
            target = target.lower().strip(".")
        log.info("Comprobación de %s", target)
        try:
            self._send(200, capture(target, light=True))
        except DockerException as e:
            log.exception("Error de Docker comprobando %s", target)
            self._send(502, {"host": target, "reachable": False, "error": f"Error de Docker: {e}"})

    def log_message(self, fmt: str, *args) -> None:  # Silenciar el log por petición por defecto.
        return


if __name__ == "__main__":
    log.info("Lanzador de capturas (imagen %s, red %s)", IMAGE, NETWORK)
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
