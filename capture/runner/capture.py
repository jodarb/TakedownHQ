"""Visita un host (https y, si falla, http) o una URL concreta, sigue redirecciones, calcula
huellas para detectar cambios y hace una captura. Escribe UNA línea JSON en stdout con el resultado.

Uso: capture.py <host|url> [--light]. Con --light (comprobación de vida) no hace captura de
pantalla ni calcula el hash visual: solo responde si hay web, con su código, título y URL final.

Se ejecuta dentro de un contenedor efímero, sin privilegios y en una red aislada. Además bloquea
cualquier petición a IPs privadas, de loopback o de enlace local (anti-SSRF): un dominio malicioso
no puede usarlo para sondear la red local ni el host.
"""

import base64
import contextlib
import hashlib
import io
import ipaddress
import json
import random
import re
import socket
import ssl
import string
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from functools import lru_cache
from urllib.parse import urljoin, urlsplit

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.x509.oid import ExtensionOID, NameOID
from PIL import Image
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

NAV_TIMEOUT_MS = 25_000
SETTLE_MS = 2_000
VIEWPORT = {"width": 1366, "height": 768}
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)
HOST_RE = re.compile(r"^(?=.{1,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{2,63}$")

# Análisis del phishing (solo en la visita completa): límites para que el resultado sea pequeño.
MAX_REQUESTS = 300
MAX_SCRIPTS = 25
MAX_SCRIPT_BYTES = 400_000
MAX_INDICATORS = 50
# Indicadores de kits de phishing: adónde envían los datos robados. Se buscan en el HTML, en el
# código de los scripts y en las URLs de las peticiones.
INDICATOR_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("telegram_bot", re.compile(r"api\.telegram\.org/bot(\d{6,12}:[A-Za-z0-9_-]{30,40})")),
    ("telegram_bot", re.compile(r"[\"'](\d{8,12}:AA[A-Za-z0-9_-]{30,36})[\"']")),
    ("telegram_chat", re.compile(r"chat_id[\"']?\s*[:=]\s*[\"']?(-?\d{6,16})")),
    (
        "webhook",
        re.compile(r"(https://(?:canary\.|ptb\.)?discord(?:app)?\.com/api/webhooks/\d+/[\w-]+)"),
    ),
    ("webhook", re.compile(r"(https://hooks\.slack\.com/services/[\w/]+)")),
    ("webhook", re.compile(r"(https://webhook\.site/[\w-]+)")),
    ("form_service", re.compile(r"(https://formsubmit\.co/[\w@.%+-]+)")),
    ("form_service", re.compile(r"(https://formspree\.io/f/\w+)")),
    ("form_service", re.compile(r"(https://getform\.io/f/[\w-]+)")),
    ("form_service", re.compile(r"(https://docs\.google\.com/forms/[\w/-]+)")),
    ("backend_service", re.compile(r"(https://[\w-]+\.firebaseio\.com)")),
    ("backend_service", re.compile(r"(https://[\w-]+\.supabase\.co)")),
    ("backend_service", re.compile(r"(https://[\w-]+\.(?:ngrok-free\.app|ngrok\.io|trycloudflare\.com))")),
]

FORMS_JS = """() => {
  const field = (e) => ({
    tag: e.tagName.toLowerCase(),
    type: (e.type || '').toLowerCase(),
    name: (e.name || e.id || '').slice(0, 80),
    autocomplete: (e.autocomplete || '').slice(0, 40),
    placeholder: (e.placeholder || '').slice(0, 80),
    label: ((e.labels && e.labels[0] && e.labels[0].innerText) || e.getAttribute('aria-label') || '')
      .trim().slice(0, 80),
  });
  const inputs = (root) => Array.from(root.querySelectorAll('input, select, textarea'))
    .filter((e) => !['hidden', 'submit', 'button', 'reset', 'image'].includes((e.type || '').toLowerCase()))
    .slice(0, 50).map(field);
  const forms = Array.from(document.forms).slice(0, 20).map((f) => ({
    action: f.action || '',
    method: (f.getAttribute('method') || 'get').toLowerCase(),
    fields: inputs(f),
  }));
  const loose = Array.from(document.querySelectorAll('input, select, textarea'))
    .filter((e) => !e.form && !['hidden', 'submit', 'button', 'reset', 'image'].includes((e.type || '').toLowerCase()))
    .slice(0, 50).map(field);
  return { forms, loose_fields: loose };
}"""


def _indicators(texts: list[tuple[str, str]]) -> list[dict]:
    """Indicadores de kit encontrados en (origen, texto), sin repetir."""
    found: dict[tuple[str, str], dict] = {}
    for source, text in texts:
        for kind, pattern in INDICATOR_PATTERNS:
            for match in pattern.finditer(text):
                value = match.group(1)
                key = (kind, value)
                if key not in found and len(found) < MAX_INDICATORS:
                    found[key] = {"kind": kind, "value": value[:500], "source": source[:300]}
    return list(found.values())


@lru_cache(maxsize=256)
def _public(host: str) -> bool:
    """True si todas las IPs del host son públicas (globales)."""
    try:
        ip = ipaddress.ip_address(host.strip("[]"))
        return ip.is_global
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return True  # No resuelve: que falle la navegación con su propio error.
    return all(ipaddress.ip_address(info[4][0].split("%")[0]).is_global for info in infos)


def _literal_public(host: str) -> bool:
    """Chequeo anti-SSRF sin DNS, para cuando se sale por el VPS: resolver aquí filtraría al
    objetivo el resolver del servidor (y en la red interna ni siquiera resuelve). Bloquea IPs
    literales no públicas y nombres locales; los nombres que resuelven a IPs privadas los debe
    cortar el firewall del VPS (ver CLAUDE.md, «Salida por el VPS»)."""
    host = host.strip("[]").rstrip(".").lower()
    try:
        return ipaddress.ip_address(host).is_global
    except ValueError:
        return not (host == "localhost" or host.endswith((".localhost", ".local", ".internal")))


def _dhash(png: bytes) -> str:
    """Hash perceptual (dHash, 64 bits) en hexadecimal."""
    img = Image.open(io.BytesIO(png)).convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    px = list(img.getdata())
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = (bits << 1) | (px[row * 9 + col] > px[row * 9 + col + 1])
    return f"{bits:016x}"


def _text_hash(text: str) -> str:
    """Huella del texto visible normalizado (sin números ni espacios repetidos)."""
    normalized = re.sub(r"\s+", " ", re.sub(r"\d+", "", text.lower())).strip()
    return hashlib.sha256(normalized.encode()).hexdigest()


def _playwright_proxy(proxy: str | None) -> dict | None:
    """Config de proxy para Playwright a partir de una URL; separa credenciales si las lleva."""
    if not proxy:
        return None
    parts = urlsplit(proxy)
    server = f"{parts.scheme}://{parts.hostname}" + (f":{parts.port}" if parts.port else "")
    cfg: dict[str, str] = {"server": server}
    if parts.username:
        cfg["username"] = parts.username
    if parts.password:
        cfg["password"] = parts.password
    return cfg


def _visit(browser, url: str, light: bool = False, proxy: str | None = None) -> dict:
    context = browser.new_context(
        viewport=VIEWPORT,
        user_agent=USER_AGENT,
        ignore_https_errors=True,
        java_script_enabled=True,
        proxy=_playwright_proxy(proxy),
        # Las peticiones de un service worker no pasan por `context.route` (el guard anti-SSRF).
        service_workers="block",
    )
    blocked: list[str] = []

    allowed = _literal_public if proxy else _public

    def guard(route):
        parts = urlsplit(route.request.url)
        if parts.scheme in ("http", "https") and parts.hostname and not allowed(parts.hostname):
            blocked.append(route.request.url)
            return route.abort("blockedbyclient")
        if parts.scheme not in ("http", "https", "data", "blob", "about"):
            return route.abort("blockedbyclient")
        return route.continue_()

    context.route("**/*", guard)
    page = context.new_page()
    # Peticiones de la página y respuestas de scripts (para buscar indicadores en su código).
    requests_log: list[dict] = []
    script_responses: list = []
    if not light:

        def on_request(req):
            if len(requests_log) < MAX_REQUESTS:
                requests_log.append(
                    {"url": req.url[:500], "method": req.method, "type": req.resource_type}
                )

        def on_response(resp):
            if resp.request.resource_type == "script" and len(script_responses) < MAX_SCRIPTS:
                script_responses.append(resp)

        page.on("request", on_request)
        page.on("response", on_response)
    # Navegaciones del marco principal (incluye redirecciones por JavaScript o meta refresh).
    navigations: list[str] = []
    page.on("framenavigated", lambda f: f == page.main_frame and navigations.append(f.url))
    try:
        response = page.goto(url, wait_until="load", timeout=NAV_TIMEOUT_MS)
        page.wait_for_timeout(SETTLE_MS)
        # Cadena de redirecciones HTTP (3xx) hasta la respuesta final.
        chain: list[dict] = []
        if response is not None:
            request = response.request
            hops = []
            while request is not None:
                hops.append(request)
                request = request.redirected_from
            for req in reversed(hops):
                resp = req.response()
                chain.append({"url": req.url, "status": resp.status if resp else None, "via": "http"})
        # Redirecciones posteriores en el navegador (JavaScript, meta refresh).
        for nav in navigations:
            if nav != (chain[-1]["url"] if chain else None) and nav != "about:blank":
                chain.append({"url": nav, "status": None, "via": "browser"})
        text = page.inner_text("body") if page.query_selector("body") else ""
        png = None if light else page.screenshot(full_page=False, type="png")
        analysis = None if light else _analyze(page, requests_log, script_responses)
        return {
            "reachable": response is not None,
            "requested_url": url,
            "final_url": page.url,
            "status": response.status if response else None,
            "title": page.title()[:500],
            "redirect_chain": chain,
            "text_hash": _text_hash(text),
            "visual_hash": _dhash(png) if png else None,
            "screenshot_b64": base64.b64encode(png).decode() if png else None,
            "blocked_requests": blocked[:20],
            "analysis": analysis,
            "error": None,
        }
    finally:
        context.close()


def _analyze(page, requests_log: list[dict], script_responses: list) -> dict:
    """Formularios, peticiones e indicadores de kit de la página ya cargada. Solo metadatos: no se
    envía nada al sitio (ni siquiera datos de prueba)."""
    try:
        forms = page.evaluate(FORMS_JS)
    except PlaywrightError:
        forms = {"forms": [], "loose_fields": []}
    texts: list[tuple[str, str]] = []
    with contextlib.suppress(PlaywrightError):
        texts.append(("HTML de la página", page.content()))
    for resp in script_responses:
        try:
            body = resp.body()[:MAX_SCRIPT_BYTES].decode("utf-8", "replace")
        except PlaywrightError:
            continue
        texts.append((f"Script {resp.url}", body))
    texts.append(("Peticiones de red", "\n".join(r["url"] for r in requests_log)))
    return {
        **forms,
        "requests": requests_log,
        "indicators": _indicators(texts),
    }


TLS_TIMEOUT = 10
MAX_SANS = 200


def _name(name: x509.Name, oid) -> str | None:
    attrs = name.get_attributes_for_oid(oid)
    return str(attrs[0].value)[:200] if attrs else None


def _proxy_connect(proxy: str, host: str, port: int) -> socket.socket:
    """Abre un túnel TCP a host:port a través de un proxy HTTP (CONNECT). Para leer el certificado
    TLS cuando el contenedor sale por un proxy (no tiene salida directa)."""
    p = urlsplit(proxy)
    sock = socket.create_connection((p.hostname, p.port or 8080), timeout=TLS_TIMEOUT)
    req = f"CONNECT {host}:{port} HTTP/1.1\r\nHost: {host}:{port}\r\n"
    if p.username:
        token = base64.b64encode(f"{p.username}:{p.password or ''}".encode()).decode()
        req += f"Proxy-Authorization: Basic {token}\r\n"
    sock.sendall((req + "\r\n").encode())
    resp = b""
    while b"\r\n\r\n" not in resp:
        chunk = sock.recv(1024)
        if not chunk:
            break
        resp += chunk
    status_line = resp.split(b"\r\n", 1)[0].decode("latin1", "replace")
    if " 200 " not in status_line and not status_line.endswith(" 200"):
        sock.close()
        raise OSError(f"El proxy rechazó CONNECT: {status_line[:120]}")
    return sock


def _tls(host: str, proxy: str | None = None) -> dict:
    """Certificado que sirve el host en el puerto 443 (con SNI), sin validarlo: emisor, sujeto,
    fechas, serie, huella y nombres alternativos (SAN). Con proxy, tunela por CONNECT; sin proxy,
    conexión directa solo a IPs públicas."""
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    try:
        if proxy:
            raw = _proxy_connect(proxy, host, 443)
        else:
            infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
            addr = next(
                (i[4] for i in infos if ipaddress.ip_address(i[4][0].split("%")[0]).is_global), None
            )
            if addr is None:
                return {"error": "Resuelve a una IP privada: bloqueado"}
            raw = socket.create_connection(addr[:2], timeout=TLS_TIMEOUT)
        with raw, ctx.wrap_socket(raw, server_hostname=host) as tls:
            der = tls.getpeercert(binary_form=True)
            version = tls.version()
    except socket.gaierror as e:
        return {"error": f"No resuelve: {e}"}
    except (OSError, ssl.SSLError) as e:
        return {"error": f"Sin TLS en el puerto 443: {str(e)[:200]}"}
    if not der:
        return {"error": "El servidor no presentó certificado"}
    cert = x509.load_der_x509_certificate(der)
    try:
        san_ext = cert.extensions.get_extension_for_oid(ExtensionOID.SUBJECT_ALTERNATIVE_NAME)
        sans = san_ext.value.get_values_for_type(x509.DNSName)
    except x509.ExtensionNotFound:
        sans = []
    not_before = cert.not_valid_before_utc
    not_after = cert.not_valid_after_utc
    now = datetime.now(UTC)
    return {
        "error": None,
        "tls_version": version,
        "subject_cn": _name(cert.subject, NameOID.COMMON_NAME),
        "issuer_cn": _name(cert.issuer, NameOID.COMMON_NAME),
        "issuer_org": _name(cert.issuer, NameOID.ORGANIZATION_NAME),
        "self_signed": cert.issuer == cert.subject,
        "serial": format(cert.serial_number, "x"),
        "sha256": cert.fingerprint(hashes.SHA256()).hex(),
        "not_before": not_before.isoformat().replace("+00:00", "Z"),
        "not_after": not_after.isoformat().replace("+00:00", "Z"),
        "expired": now > not_after,
        "sans": [s.lower()[:253] for s in sans[:MAX_SANS]],
        "san_count": len(sans),
    }


def _targets(target: str) -> tuple[str, list[str]] | None:
    """(host, URLs a probar en orden): un host prueba https y http; una URL, solo ella."""
    if target.startswith(("http://", "https://")):
        parts = urlsplit(target)
        host = (parts.hostname or "").lower().strip(".")
        if parts.username or parts.password or not HOST_RE.match(host) or len(target) > 2048:
            return None
        return host, [target]
    host = target.lower().strip(".")
    if not HOST_RE.match(host):
        return None
    return host, [f"https://{host}/", f"http://{host}/"]


# --- Descubrimiento de rutas («dirbuster») ------------------------------------------------------
# Sondeo ligero de rutas de un diccionario sobre una web ya identificada. No usa el navegador: solo
# peticiones HTTP, sin seguir redirecciones (un 3xx a /login es en sí una señal). Mantiene el
# anti-SSRF: solo se conecta a hosts que resuelven a IPs públicas.
DIRB_UA = USER_AGENT
DIRB_BODY_SAMPLE = 2048  # bytes que se leen para comparar tamaños cuando no hay Content-Length
# Códigos que cuentan como «algo hay aquí» (se excluye 404 y la firma del 404 blando).
DIRB_INTERESTING = {200, 201, 202, 203, 204, 206, 301, 302, 303, 307, 308, 401, 403, 405, 500, 503}
# Diferencia de tamaño que se tolera respecto al 404 blando (la base responde a cualquier ruta
# inexistente con 200): absorbe pequeñas variaciones (p. ej. la ruta reflejada en la página de
# error) sin tragarse páginas reales, que suelen diferir mucho más.
SOFT_404_SLACK = 24


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):  # No seguir redirecciones.
        return None


# Sin verificar el certificado: se sondean sitios hostiles, a menudo con TLS roto o autofirmado.
_dirb_ssl = ssl.create_default_context()
_dirb_ssl.check_hostname = False
_dirb_ssl.verify_mode = ssl.CERT_NONE


def _make_opener(proxy: str | None) -> urllib.request.OpenerDirector:
    handlers: list[urllib.request.BaseHandler] = [
        _NoRedirect(),
        urllib.request.HTTPSHandler(context=_dirb_ssl),
    ]
    if proxy:
        # Proxy HTTP del túnel al VPS: el DNS lo resuelve el proxy (sin fuga).
        handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    else:
        handlers.append(urllib.request.ProxyHandler({}))  # Ignora proxies del entorno.
    return urllib.request.build_opener(*handlers)


def _random_path() -> str:
    return "".join(random.choices(string.ascii_lowercase + string.digits, k=24))


def _resolve_base(target: str, opener, proxy: str | None) -> str | None:
    """URL base (terminada en «/») sobre la que se prueban las rutas. Un host prueba https y luego
    http; una URL usa el directorio de su ruta. Devuelve None si la base no responde."""
    if target.startswith(("http://", "https://")):
        parts = urlsplit(target)
        directory = parts.path.rsplit("/", 1)[0] + "/" if "/" in parts.path else "/"
        bases = [f"{parts.scheme}://{parts.netloc}{directory}"]
    else:
        host = target.lower().strip(".")
        bases = [f"https://{host}/", f"http://{host}/"]
    for base in bases:
        host = urlsplit(base).hostname or ""
        # Con proxy (VPS) no se resuelve aquí (fuga de DNS): solo el chequeo sin DNS.
        if not (_literal_public(host) if proxy else _public(host)):
            continue
        if _probe(base, _random_path(), 10.0, opener) is not None:
            return base
    return None


def _probe(base: str, path: str, timeout: float, opener) -> dict | None:
    """GET de `base + path` sin seguir redirecciones. Devuelve estado, tamaño, tipo y destino."""
    url = urljoin(base, path.lstrip("/"))
    req = urllib.request.Request(url, method="GET", headers={"User-Agent": DIRB_UA})
    try:
        with opener.open(req, timeout=timeout) as resp:
            status = resp.status
            headers = resp.headers
            body = resp.read(DIRB_BODY_SAMPLE)
            location = None
    except urllib.error.HTTPError as e:  # 3xx (sin seguir), 4xx y 5xx llegan aquí.
        status = e.code
        headers = e.headers
        body = b""
        location = e.headers.get("Location") if e.headers else None
    except Exception:  # noqa: BLE001 — una ruta no sondeable (TLS, DNS, HTTP malformado…) no para el escaneo.
        return None
    length = headers.get("Content-Length") if headers else None
    try:
        size = int(length) if length is not None else len(body)
    except ValueError:
        size = len(body)
    return {
        "path": path,
        "url": url,
        "status": status,
        "size": size,
        "content_type": (headers.get("Content-Type") if headers else None),
        "location": location,
    }


def _is_hit(res: dict, baseline: dict | None) -> bool:
    status = res["status"]
    if status == 404 or status not in DIRB_INTERESTING:
        return False
    # 404 blando: la base responde a cualquier ruta inexistente con el mismo código y tamaño.
    soft_404 = (
        baseline is not None
        and baseline["status"] == status
        and abs(res["size"] - baseline["size"]) <= SOFT_404_SLACK
    )
    return not soft_404


def _dirb(
    target: str, paths: list[str], max_requests: int, concurrency: int, timeout: float,
    proxy: str | None = None,
) -> dict:
    opener = _make_opener(proxy)
    base = _resolve_base(target, opener, proxy)
    if base is None:
        return {"target": target, "error": "La base no responde (ni https ni http)", "found": []}
    baseline = _probe(base, _random_path(), timeout, opener)
    candidates = list(dict.fromkeys(p.strip() for p in paths if p.strip()))[:max_requests]
    found: list[dict] = []
    with ThreadPoolExecutor(max(1, min(concurrency, 30))) as pool:
        results = pool.map(lambda p: _probe(base, p, timeout, opener), candidates)
        found.extend(r for r in results if r is not None and _is_hit(r, baseline))
    found.sort(key=lambda r: r["path"])
    return {
        "target": target,
        "base": base,
        "checked": len(candidates),
        "baseline_status": baseline["status"] if baseline else None,
        "found": found,
    }


def _run_dirb(args: list[str]) -> None:
    def opt(name: str, default: str) -> str:
        return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else default

    target = next((a for a in args if not a.startswith("--")), "")
    parsed = _targets(target)
    if parsed is None:
        print(json.dumps({"target": target, "error": "Host o URL no válidos", "found": []}))
        return
    try:
        raw = base64.b64decode(opt("--paths-b64", "")).decode("utf-8", "replace")
    except ValueError:
        raw = ""
    paths = raw.splitlines()
    result = _dirb(
        target,
        paths,
        max_requests=int(opt("--max", "500")),
        concurrency=int(opt("--concurrency", "8")),
        timeout=int(opt("--timeout-ms", "8000")) / 1000.0,
        proxy=opt("--proxy", "") or None,
    )
    print(json.dumps(result))


# Servicios que devuelven la IP pública en texto plano (para what-is-my-ip de la salida).
WHOAMI_URLS = ("https://api.ipify.org", "https://ifconfig.me/ip", "https://icanhazip.com")


def _run_whoami(args: list[str]) -> None:
    """Consulta la IP pública de salida a través del proxy indicado (o directa si no hay)."""
    proxy = (args[args.index("--proxy") + 1] if "--proxy" in args else "") or None
    opener = _make_opener(proxy)
    for url in WHOAMI_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "curl/8"})
            with opener.open(req, timeout=15) as resp:
                ip = resp.read(64).decode("utf-8", "replace").strip()
            if ip:
                print(json.dumps({"ok": True, "ip": ip}))
                return
        except Exception:  # noqa: BLE001 — probar el siguiente servicio.
            continue
    print(json.dumps({"ok": False, "error": "No se pudo obtener la IP de salida"}))


def main() -> None:
    args = sys.argv[1:]
    if "--whoami" in args:
        return _run_whoami(args)
    if "--dirb" in args:
        return _run_dirb(args)
    light = "--light" in args
    proxy = (args[args.index("--proxy") + 1] if "--proxy" in args else "") or None
    target = next((a for a in args if not a.startswith("--")), "")
    parsed = _targets(target)
    if parsed is None:
        print(json.dumps({"host": target, "reachable": False, "error": "Host o URL no válidos"}))
        return
    host, urls = parsed
    # Con proxy (VPS), la salida y el DNS los hace el túnel: aquí solo el chequeo sin DNS.
    if not (_literal_public(host) if proxy else _public(host)):
        print(json.dumps({"host": host, "reachable": False, "error": "Resuelve a una IP privada: bloqueado"}))
        return

    result: dict = {"host": host, "reachable": False, "error": None, "attempts": []}
    with sync_playwright() as p:
        browser = p.chromium.launch(
            # El contenedor ya es el aislamiento (sin privilegios, sin capabilities); el sandbox de
            # Chromium necesitaría user namespaces o CAP_SYS_ADMIN.
            # WebRTC solo por el proxy: si no, STUN podría revelar la IP real.
            args=[
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-gpu",
                "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
            ],
        )
        try:
            for url in urls:
                try:
                    visit = _visit(browser, url, light, proxy)
                except PlaywrightError as e:
                    result["attempts"].append({"url": url, "error": str(e).splitlines()[0][:300]})
                    continue
                result.update(visit)
                result["attempts"].append({"url": url, "error": None})
                break
            else:
                result["error"] = (
                    "Sin respuesta HTTP" if len(urls) == 1 else "Sin respuesta HTTP en https ni http"
                )
        finally:
            browser.close()
    # Certificado TLS del host (solo en la visita completa).
    if not light:
        result["tls"] = _tls(host, proxy)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
