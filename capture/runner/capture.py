"""Visita un host (https y, si falla, http) o una URL concreta, sigue redirecciones, calcula
huellas para detectar cambios y hace una captura. Escribe UNA línea JSON en stdout con el resultado.

Uso: capture.py <host|url> [--light]. Con --light (comprobación de vida) no hace captura de
pantalla ni calcula el hash visual: solo responde si hay web, con su código, título y URL final.

Se ejecuta dentro de un contenedor efímero, sin privilegios y en una red aislada. Además bloquea
cualquier petición a IPs privadas, de loopback o de enlace local (anti-SSRF): un dominio malicioso
no puede usarlo para sondear la red local ni el host.
"""

import base64
import hashlib
import io
import ipaddress
import json
import re
import socket
import sys
from functools import lru_cache
from urllib.parse import urlsplit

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


def _visit(browser, url: str, light: bool = False) -> dict:
    context = browser.new_context(
        viewport=VIEWPORT, user_agent=USER_AGENT, ignore_https_errors=True, java_script_enabled=True
    )
    blocked: list[str] = []

    def guard(route):
        parts = urlsplit(route.request.url)
        if parts.scheme in ("http", "https") and parts.hostname and not _public(parts.hostname):
            blocked.append(route.request.url)
            return route.abort("blockedbyclient")
        if parts.scheme not in ("http", "https", "data", "blob", "about"):
            return route.abort("blockedbyclient")
        return route.continue_()

    context.route("**/*", guard)
    page = context.new_page()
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
            "error": None,
        }
    finally:
        context.close()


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


def main() -> None:
    args = sys.argv[1:]
    light = "--light" in args
    target = next((a for a in args if not a.startswith("--")), "")
    parsed = _targets(target)
    if parsed is None:
        print(json.dumps({"host": target, "reachable": False, "error": "Host o URL no válidos"}))
        return
    host, urls = parsed
    if not _public(host):
        print(json.dumps({"host": host, "reachable": False, "error": "Resuelve a una IP privada: bloqueado"}))
        return

    result: dict = {"host": host, "reachable": False, "error": None, "attempts": []}
    with sync_playwright() as p:
        browser = p.chromium.launch(
            # El contenedor ya es el aislamiento (sin privilegios, sin capabilities); el sandbox de
            # Chromium necesitaría user namespaces o CAP_SYS_ADMIN.
            args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
        )
        try:
            for url in urls:
                try:
                    visit = _visit(browser, url, light)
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
    print(json.dumps(result))


if __name__ == "__main__":
    main()
