"""Descubrimiento pasivo de subdominios mediante Certificate Transparency.

Fuente principal: crt.sh (todos los certificados emitidos para *.dominio). Si falla (es habitual
que responda 502/503), se usa la API pública de Cert Spotter (SSLMate), limitada sin clave a
unas pocas peticiones por hora, por lo que solo se leen unas pocas páginas.
Es pasivo: no se consulta la infraestructura del dominio.
"""

import time
from typing import Any

import httpx

from app.models.asset import AssetType
from app.tools.base import AssetSnapshot, DefaultConfig, Tool, ToolError, ToolResult

HEADERS = {"User-Agent": "TakedownHQ/0.1"}
CRTSH_TIMEOUT = httpx.Timeout(90.0, connect=15.0)
CRTSH_ATTEMPTS = 3
CERTSPOTTER_URL = "https://api.certspotter.com/v1/issuances"
CERTSPOTTER_MAX_PAGES = 5
# Tope del listado que se guarda en el activo (el recuento sí es el total).
MAX_STORED = 5000


def _clean(names: list[str], domain: str) -> set[str]:
    """Nombres DNS de certificados → subdominios de `domain` (sin comodines ni el propio dominio)."""
    suffix = "." + domain
    found = set()
    for raw in names:
        for name in raw.split("\n"):
            name = name.strip().lower().rstrip(".").removeprefix("*.")
            if name.endswith(suffix) and name != domain and " " not in name:
                found.add(name)
    return found


def _from_crtsh(client: httpx.Client, domain: str) -> tuple[set[str], int]:
    last_error = ""
    for attempt in range(CRTSH_ATTEMPTS):
        try:
            res = client.get(
                "https://crt.sh/",
                params={"q": f"%.{domain}", "output": "json"},
                timeout=CRTSH_TIMEOUT,
            )
            if res.status_code == 200:
                rows: list[dict[str, Any]] = res.json()
                names = [r.get("name_value", "") for r in rows]
                return _clean(names, domain), len(rows)
            last_error = f"HTTP {res.status_code}"
        except (httpx.HTTPError, ValueError) as e:
            last_error = str(e) or type(e).__name__
        time.sleep(2 * (attempt + 1))
    raise ToolError(f"crt.sh no disponible ({last_error})")


def _from_certspotter(client: httpx.Client, domain: str) -> tuple[set[str], int, bool]:
    """Devuelve (subdominios, certificados leídos, ¿quedaron páginas sin leer?)."""
    params = {"domain": domain, "include_subdomains": "true", "expand": "dns_names"}
    found: set[str] = set()
    certs = 0
    for _ in range(CERTSPOTTER_MAX_PAGES):
        try:
            res = client.get(CERTSPOTTER_URL, params=params, timeout=30.0)
        except httpx.HTTPError as e:
            raise ToolError(f"Cert Spotter no disponible ({e})") from e
        if res.status_code == 429:
            if certs:
                return found, certs, True
            raise ToolError("Cert Spotter: límite de peticiones alcanzado, reintenta más tarde")
        if res.status_code != 200:
            raise ToolError(f"Cert Spotter respondió HTTP {res.status_code}")
        page: list[dict[str, Any]] = res.json()
        if not page:
            return found, certs, False
        certs += len(page)
        for cert in page:
            found |= _clean(cert.get("dns_names", []), domain)
        params["after"] = page[-1]["id"]
    return found, certs, True


class SubdomainsTool(Tool):
    key = "subdomains"
    name = "Subdominios (CT)"
    description = (
        "Descubre subdominios de forma pasiva a partir de los certificados TLS publicados en "
        "Certificate Transparency (crt.sh, con Cert Spotter como respaldo). Actualiza el número "
        "de subdominios y su listado."
    )
    asset_types = frozenset({AssetType.DOMAIN})
    writes = ("subdomain_count", "subdomains")
    default_config = DefaultConfig(enabled=True, trigger_on_create=True)

    def run(
        self, asset: AssetSnapshot, settings: dict[str, Any], params: dict[str, Any]
    ) -> ToolResult:
        domain = asset.value
        partial = False
        with httpx.Client(headers=HEADERS, follow_redirects=True) as client:
            try:
                found, certs = _from_crtsh(client, domain)
                source = "crt.sh"
                crtsh_error = None
            except ToolError as e:
                crtsh_error = str(e)
                found, certs, partial = _from_certspotter(client, domain)
                source = "Cert Spotter"

        subdomains = sorted(found)
        output: dict[str, Any] = {
            "source": source,
            "count": len(subdomains),
            "certificates": certs,
        }
        if crtsh_error:
            output["fallback_reason"] = crtsh_error
        if partial:
            output["partial"] = (
                f"Resultado parcial: solo se leyeron {CERTSPOTTER_MAX_PAGES} páginas de Cert Spotter"
            )
        return ToolResult(
            changes={"subdomain_count": len(subdomains), "subdomains": subdomains[:MAX_STORED]},
            output=output,
        )
