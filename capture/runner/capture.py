"""Visita un host (https y, si falla, http) o una URL concreta, sigue redirecciones, calcula
huellas para detectar cambios y hace una captura. Escribe UNA línea JSON en stdout con el resultado.

Uso: capture.py <host|url> [--light] [--ua-b64 <json en base64>]; también --dirb, --download y
--whoami (ver main). Con --light (comprobación de vida) no hace captura de pantalla ni calcula el
hash visual: solo responde si hay web, con su código, título y URL final.

Con --ua-b64 (lista de {label, user_agent, mobile}) visita la web con cada user agent: el primero
es el principal (sus datos van en la raíz del resultado) y el resto va en `variants`, cada uno con
su captura. Qué variantes se guardan lo decide el worker (tools/user_agents.py). Con
--until-online (comprobación de vida), se detiene en el primer user agent que ve la web en línea
(responde con un código inferior a 400).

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
import urllib.parse
import urllib.request
import zipfile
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
# Pantalla de móvil para los user agents marcados como móviles (los kits miran también el tamaño
# de pantalla y el táctil, no solo la cabecera).
MOBILE_VIEWPORT = {"width": 390, "height": 844}
# Rotación de user agents: los mismos límites que el lanzador.
MAX_USER_AGENTS = 16
UA_LABEL_MAX = 60
UA_MAX = 512
UA_RE = re.compile(r"^[\x20-\x7e]+$")
LABEL_RE = re.compile(r"^[^\x00-\x1f\x7f]+$")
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


def _simhash(text: str) -> str:
    """Simhash de 64 bits de las palabras del texto visible: dos versiones de la misma página quedan
    a poca distancia; dos páginas distintas, lejos. Sirve para comparar lo que ve cada user agent
    sin que cuenten los menús de móvil o los banners."""
    words = re.findall(r"[^\W\d_]{3,}", text.lower())
    if not words:
        return f"{0:016x}"
    weights = [0] * 64
    for word, count in _counts(words).items():
        h = int.from_bytes(hashlib.blake2b(word.encode(), digest_size=8).digest(), "big")
        for bit in range(64):
            weights[bit] += count if h >> bit & 1 else -count
    return f"{sum(1 << bit for bit in range(64) if weights[bit] > 0):016x}"


def _counts(words: list[str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for w in words:
        counts[w] = counts.get(w, 0) + 1
    return counts


def _user_agents(raw: str | None) -> list[dict] | None:
    """Lista de user agents de --ua-b64, validada (la valida también el lanzador). None si no se
    pasa o no es válida: se visita solo con el user agent por defecto."""
    if not raw:
        return None
    try:
        items = json.loads(base64.b64decode(raw))
    except ValueError:
        return None
    if not isinstance(items, list) or not 0 < len(items) <= MAX_USER_AGENTS:
        return None
    result = []
    for item in items:
        if not isinstance(item, dict):
            return None
        label, ua = str(item.get("label") or ""), str(item.get("user_agent") or "")
        if not (0 < len(label) <= UA_LABEL_MAX and 0 < len(ua) <= UA_MAX):
            return None
        if not (LABEL_RE.match(label) and UA_RE.match(ua)):
            return None
        result.append({"label": label, "user_agent": ua, "mobile": bool(item.get("mobile"))})
    return result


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


def _visit(
    browser, url: str, light: bool = False, proxy: str | None = None, agent: dict | None = None
) -> dict:
    mobile = bool(agent and agent.get("mobile"))
    context = browser.new_context(
        viewport=MOBILE_VIEWPORT if mobile else VIEWPORT,
        is_mobile=mobile,
        has_touch=mobile,
        user_agent=agent["user_agent"] if agent else USER_AGENT,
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
            "text_simhash": _simhash(text),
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
    # Una IPv6 va entre corchetes en «host:puerto».
    authority = f"[{host}]:{port}" if ":" in host else f"{host}:{port}"
    req = f"CONNECT {authority} HTTP/1.1\r\nHost: {authority}\r\n"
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


def _url_host_ok(host: str) -> bool:
    """Host de una URL: un nombre DNS o una IP literal (IPv4 o IPv6). Si es pública o no lo decide
    después el anti-SSRF (`_public` / `_literal_public`)."""
    if HOST_RE.match(host):
        return True
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def _targets(target: str) -> tuple[str, list[str]] | None:
    """(host, URLs a probar en orden): un host prueba https y http; una URL, solo ella."""
    if target.startswith(("http://", "https://")):
        try:
            parts = urlsplit(target)
            host = (parts.hostname or "").lower().strip(".")
        except ValueError:
            return None
        if parts.username or parts.password or not _url_host_ok(host) or len(target) > 2048:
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


# --- Contenido descargable ----------------------------------------------------------------------
# Si una URL sirve un fichero (APK, EXE, ZIP, PDF, documentos con macros…), se descarga con un tope
# de tamaño y se devuelve con su tipo real (por la firma de sus primeros bytes, no por lo que dice
# el servidor) y sus hashes. Nunca se ejecuta ni se abre nada: solo se leen bytes. Las páginas web
# no se guardan (de eso se encarga la captura). Sigue redirecciones, con el anti-SSRF en cada salto.
DOWNLOAD_TIMEOUT = 60
DOWNLOAD_CHUNK = 256 * 1024
MAX_ZIP_ENTRIES = 50
# Firmas al principio del fichero: (bytes, tipo MIME, descripción).
MAGIC: list[tuple[bytes, str, str]] = [
    (b"MZ", "application/x-dosexec", "Ejecutable de Windows (PE)"),
    (b"\x7fELF", "application/x-executable", "Ejecutable de Linux (ELF)"),
    (b"\xcf\xfa\xed\xfe", "application/x-mach-binary", "Ejecutable de macOS (Mach-O)"),
    (b"\xce\xfa\xed\xfe", "application/x-mach-binary", "Ejecutable de macOS (Mach-O)"),
    (b"\xca\xfe\xba\xbe", "application/x-mach-binary", "Ejecutable de macOS (universal) o clase Java"),
    (b"dex\n", "application/vnd.android.dex", "Código de Android (DEX)"),
    (b"%PDF-", "application/pdf", "Documento PDF"),
    (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "application/x-ole-storage",
     "Documento de Office antiguo o instalador MSI (OLE2)"),
    (b"{\\rtf", "application/rtf", "Documento RTF"),
    (b"Rar!\x1a\x07", "application/vnd.rar", "Archivo RAR"),
    (b"7z\xbc\xaf\x27\x1c", "application/x-7z-compressed", "Archivo 7-Zip"),
    (b"\x1f\x8b", "application/gzip", "Archivo GZIP"),
    (b"BZh", "application/x-bzip2", "Archivo BZIP2"),
    (b"\xfd7zXZ\x00", "application/x-xz", "Archivo XZ"),
    (b"MSCF", "application/vnd.ms-cab-compressed", "Archivo CAB"),
    (b"L\x00\x00\x00\x01\x14\x02\x00", "application/x-ms-shortcut", "Acceso directo de Windows (LNK)"),
    (b"\x89PNG\r\n\x1a\n", "image/png", "Imagen PNG"),
    (b"\xff\xd8\xff", "image/jpeg", "Imagen JPEG"),
    (b"GIF8", "image/gif", "Imagen GIF"),
    (b"koly", "application/x-apple-diskimage", "Imagen de disco de macOS (DMG)"),
]
# Ficheros ZIP que en realidad son otra cosa, por las entradas que contienen.
ZIP_KINDS: list[tuple[str, str, str]] = [
    ("AndroidManifest.xml", "application/vnd.android.package-archive", "Aplicación de Android (APK)"),
    ("word/document.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
     "Documento de Word"),
    ("xl/workbook.xml", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
     "Hoja de Excel"),
    ("xl/workbook.bin", "application/vnd.ms-excel.sheet.binary.macroenabled.12", "Hoja de Excel"),
    ("ppt/presentation.xml",
     "application/vnd.openxmlformats-officedocument.presentationml.presentation",
     "Presentación de PowerPoint"),
    ("META-INF/MANIFEST.MF", "application/java-archive", "Archivo Java (JAR)"),
    ("Payload/", "application/octet-stream", "Aplicación de iOS (IPA)"),
]
EXECUTABLE_MIMES = {
    "application/x-dosexec", "application/x-executable", "application/x-mach-binary",
    "application/vnd.android.package-archive", "application/vnd.android.dex",
    "application/java-archive", "application/x-ms-shortcut",
}
SCRIPT_SHEBANG = re.compile(rb"^#!\s*/\S+")
HTML_START = re.compile(rb"^\s*(<!doctype\s+html|<html|<head|<body|<script|<meta|<title|<!--)", re.I)
# Formulario de confirmación de Google Drive para ficheros que no puede analizar («¿descargar de
# todas formas?»): se sigue una vez para obtener el fichero.
DRIVE_FORM = re.compile(rb'<form[^>]+id="download-form"[^>]+action="([^"]+)"[^>]*>(.*?)</form>', re.S)
HIDDEN_INPUT = re.compile(rb'<input[^>]+type="hidden"[^>]+name="([^"]+)"[^>]+value="([^"]*)"')


class _GuardedRedirect(urllib.request.HTTPRedirectHandler):
    """Sigue redirecciones solo a http(s) y a hosts permitidos (anti-SSRF en cada salto)."""

    def __init__(self, allowed) -> None:
        super().__init__()
        self.allowed = allowed
        self.chain: list[dict] = []

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parts = urlsplit(newurl)
        if parts.scheme not in ("http", "https") or not self.allowed(parts.hostname or ""):
            raise urllib.error.URLError(f"Redirección bloqueada: {newurl[:200]}")
        self.chain.append({"url": req.full_url, "status": code, "via": "http"})
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _platform_url(url: str) -> tuple[str, str | None]:
    """URL de descarga directa de las plataformas habituales (Google Drive, Dropbox) y su nombre;
    el resto, tal cual."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if host in ("drive.google.com", "docs.google.com"):
        m = re.search(r"/file/d/([\w-]{10,})", parts.path) or re.search(r"[?&]id=([\w-]{10,})", parts.query)
        if m:
            return f"https://drive.google.com/uc?export=download&id={m.group(1)}", "Google Drive"
    if host in ("dropbox.com", "www.dropbox.com"):
        query = re.sub(r"(^|&)dl=0", r"\1dl=1", parts.query)
        if "dl=1" not in query:
            query = f"{query}&dl=1" if query else "dl=1"
        return parts._replace(query=query).geturl(), "Dropbox"
    return url, None


def _filename(headers, url: str) -> str | None:
    """Nombre del fichero: Content-Disposition (filename* o filename) o el último tramo de la ruta."""
    disposition = headers.get("Content-Disposition") or ""
    m = re.search(r"filename\*\s*=\s*[^']*'[^']*'([^;]+)", disposition, re.I)
    if m:
        name = urllib.parse.unquote(m.group(1).strip().strip('"'))
    else:
        m = re.search(r'filename\s*=\s*"?([^";]+)"?', disposition, re.I)
        name = m.group(1).strip() if m else urllib.parse.unquote(urlsplit(url).path.rsplit("/", 1)[-1])
    name = name.replace("\\", "/").rsplit("/", 1)[-1].strip()
    return "".join(ch for ch in name if ch.isprintable())[:255] or None


def _sniff(data: bytes) -> dict:
    """Tipo real del fichero por su firma. En los ZIP mira las entradas (APK, Office, JAR…) y
    si los documentos de Office llevan macros."""
    info: dict = {"mime": None, "kind": None, "macros": False, "zip_entries": None}
    if data.startswith((b"PK\x03\x04", b"PK\x05\x06")):
        info.update(mime="application/zip", kind="Archivo ZIP")
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                names = zf.namelist()
        except (zipfile.BadZipFile, ValueError, OSError):
            return info
        info["zip_entries"] = {"count": len(names), "sample": names[:MAX_ZIP_ENTRIES]}
        for marker, mime, kind in ZIP_KINDS:
            if any(n == marker or (marker.endswith("/") and n.startswith(marker)) for n in names):
                info.update(mime=mime, kind=kind)
                break
        info["macros"] = any(n.lower().endswith("vbaproject.bin") for n in names)
        return info
    for sig, mime, kind in MAGIC:
        if data.startswith(sig):
            info.update(mime=mime, kind=kind)
            # Los OLE2 (doc, xls, msi) pueden llevar macros: se buscan las marcas de VBA.
            if mime == "application/x-ole-storage":
                info["macros"] = b"V\x00B\x00A\x00" in data or b"_VBA_PROJECT" in data
            return info
    if len(data) > 0x8006 and data[0x8001:0x8006] == b"CD001":
        info.update(mime="application/x-iso9660-image", kind="Imagen de disco (ISO)")
    elif SCRIPT_SHEBANG.match(data):
        info.update(mime="text/x-script", kind="Script")
    elif data.lstrip()[:5].lower() == b"<?xml" and b"<svg" in data[:4096].lower():
        info.update(mime="image/svg+xml", kind="Imagen SVG (puede llevar scripts)")
    elif HTML_START.match(data[:1024]):
        info.update(mime="text/html", kind="Página web")
    return info


def _fetch(opener, url: str, max_bytes: int) -> dict:
    """GET con el tope de tamaño. Devuelve cabeceras, URL final, cuerpo y si se cortó."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    with opener.open(req, timeout=DOWNLOAD_TIMEOUT) as resp:
        declared = resp.headers.get("Content-Length")
        body = bytearray()
        too_large = False
        while chunk := resp.read(DOWNLOAD_CHUNK):
            body.extend(chunk)
            if len(body) > max_bytes:
                too_large = True
                break
        return {
            "status": resp.status,
            "final_url": resp.geturl(),
            "headers": resp.headers,
            "declared_size": int(declared) if declared and declared.isdigit() else None,
            "body": bytes(body[:max_bytes]),
            "too_large": too_large,
        }


def _download(url: str, max_bytes: int, proxy: str | None) -> dict:
    allowed = _literal_public if proxy else _public
    host = (urlsplit(url).hostname or "").lower()
    if not allowed(host):
        return {"target": url, "error": "Resuelve a una IP privada: bloqueado"}
    fetch_url, platform = _platform_url(url)
    redirects = _GuardedRedirect(allowed)
    handlers: list[urllib.request.BaseHandler] = [
        redirects,
        urllib.request.HTTPSHandler(context=_dirb_ssl),
        urllib.request.ProxyHandler({"http": proxy, "https": proxy} if proxy else {}),
    ]
    opener = urllib.request.build_opener(*handlers)
    result: dict = {"target": url, "fetched_url": fetch_url, "platform": platform, "error": None}
    try:
        res = _fetch(opener, fetch_url, max_bytes)
        sniff = _sniff(res["body"])
        # Google Drive: aviso de «no se puede analizar en busca de virus» con formulario de
        # confirmación. Se envía una vez (GET con sus campos ocultos) para obtener el fichero.
        if platform == "Google Drive" and sniff["mime"] == "text/html":
            form = DRIVE_FORM.search(res["body"])
            if form:
                action = form.group(1).decode("utf-8", "replace").replace("&amp;", "&")
                fields = {
                    k.decode("utf-8", "replace"): v.decode("utf-8", "replace")
                    for k, v in HIDDEN_INPUT.findall(form.group(2))
                }
                confirm_url = f"{action}?{urllib.parse.urlencode(fields)}"
                if urlsplit(confirm_url).scheme == "https" and allowed(urlsplit(confirm_url).hostname or ""):
                    res = _fetch(opener, confirm_url, max_bytes)
                    sniff = _sniff(res["body"])
    except urllib.error.HTTPError as e:
        return {**result, "status": e.code, "error": f"HTTP {e.code}", "redirect_chain": redirects.chain}
    except Exception as e:  # noqa: BLE001 — cualquier fallo de red o TLS es un resultado, no un error del runner.
        return {**result, "error": str(e).splitlines()[0][:300] if str(e) else type(e).__name__,
                "redirect_chain": redirects.chain}

    headers = res["headers"]
    body: bytes = res["body"]
    declared_type = (headers.get("Content-Type") or "").split(";")[0].strip().lower() or None
    attachment = "attachment" in (headers.get("Content-Disposition") or "").lower()
    chain = [*redirects.chain, {"url": res["final_url"], "status": res["status"], "via": "http"}]
    result.update(
        status=res["status"],
        final_url=res["final_url"],
        redirect_chain=chain,
        declared_type=declared_type,
        declared_size=res["declared_size"],
        attachment=attachment,
    )
    looks_html = sniff["mime"] == "text/html" or (
        sniff["mime"] is None and declared_type in ("text/html", "application/xhtml+xml")
    )
    if not body:
        return {**result, "is_file": False, "reason": "La respuesta está vacía"}
    if looks_html and not attachment:
        return {**result, "is_file": False, "reason": "La URL sirve una página web, no un fichero"}
    result.update(
        is_file=True,
        filename=_filename(headers, res["final_url"]),
        mime=sniff["mime"] or declared_type or "application/octet-stream",
        kind=sniff["kind"],
        macros=sniff["macros"],
        executable=(sniff["mime"] or "") in EXECUTABLE_MIMES or sniff["mime"] == "text/x-script",
        zip_entries=sniff["zip_entries"],
    )
    if res["too_large"]:
        # Sin el fichero completo no hay hash fiable: se informa y no se guarda.
        return {**result, "too_large": True, "size": res["declared_size"]}
    return {
        **result,
        "too_large": False,
        "size": len(body),
        "sha256": hashlib.sha256(body).hexdigest(),
        # SHA-1 y MD5: huellas para buscar el fichero en servicios de reputación, no seguridad.
        "sha1": hashlib.sha1(body).hexdigest(),
        "md5": hashlib.md5(body).hexdigest(),
        "content_b64": base64.b64encode(body).decode(),
    }


def _run_download(args: list[str]) -> None:
    def opt(name: str, default: str) -> str:
        return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else default

    target = next((a for a in args if not a.startswith("--") and a.startswith("http")), "")
    parsed = _targets(target)
    if parsed is None or not target.startswith(("http://", "https://")):
        print(json.dumps({"target": target, "error": "URL no válida"}))
        return
    try:
        max_bytes = max(1, int(opt("--max-bytes", str(25 * 2**20))))
    except ValueError:
        max_bytes = 25 * 2**20
    print(json.dumps(_download(target, max_bytes, opt("--proxy", "") or None)))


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


def _visit_any(browser, urls: list[str], light: bool, proxy: str | None, agent: dict | None) -> dict:
    """Visita la primera URL que responda (https y, si falla, http) con el user agent `agent`."""
    result: dict = {"reachable": False, "error": None, "attempts": []}
    if agent:
        result.update(label=agent["label"], user_agent=agent["user_agent"], mobile=agent["mobile"])
    for url in urls:
        try:
            visit = _visit(browser, url, light, proxy, agent)
        except PlaywrightError as e:
            result["attempts"].append({"url": url, "error": str(e).splitlines()[0][:300]})
            continue
        result.update(visit)
        result["attempts"].append({"url": url, "error": None})
        return result
    result["error"] = "Sin respuesta HTTP" if len(urls) == 1 else "Sin respuesta HTTP en https ni http"
    return result


def _online(visits: list[dict]) -> bool:
    """La última visita ve la web en línea (responde con un código inferior a 400)."""
    last = visits[-1]
    status = last.get("status")
    return bool(last.get("reachable")) and status is not None and status < 400


def main() -> None:
    args = sys.argv[1:]
    if "--whoami" in args:
        return _run_whoami(args)
    if "--dirb" in args:
        return _run_dirb(args)
    if "--download" in args:
        return _run_download(args)
    light = "--light" in args
    proxy = (args[args.index("--proxy") + 1] if "--proxy" in args else "") or None
    opt_ua = args[args.index("--ua-b64") + 1] if "--ua-b64" in args else None
    values = {proxy, opt_ua}
    target = next((a for a in args if not a.startswith("--") and a not in values), "")
    parsed = _targets(target)
    if parsed is None:
        print(json.dumps({"host": target, "reachable": False, "error": "Host o URL no válidos"}))
        return
    host, urls = parsed
    # Con proxy (VPS), la salida y el DNS los hace el túnel: aquí solo el chequeo sin DNS.
    if not (_literal_public(host) if proxy else _public(host)):
        print(json.dumps({"host": host, "reachable": False, "error": "Resuelve a una IP privada: bloqueado"}))
        return

    agents = _user_agents(opt_ua)
    until_online = "--until-online" in args
    result: dict = {"host": host}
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
            if not agents:
                result.update(_visit_any(browser, urls, light, proxy, None))
            else:
                # El principal primero; después, cada uno de los demás con su propio contexto.
                result.update(_visit_any(browser, urls, light, proxy, agents[0]))
                result["variants"] = []
                for agent in agents[1:]:
                    if until_online and _online(result["variants"][-1:] or [result]):
                        break
                    result["variants"].append(_visit_any(browser, urls, light, proxy, agent))
        finally:
            browser.close()
    # Certificado TLS del host (solo en la visita completa).
    if not light:
        result["tls"] = _tls(host, proxy)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
