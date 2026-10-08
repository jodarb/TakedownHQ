"""Utilidades RDAP compartidas por las herramientas: bootstrap de IANA y lectura de entidades."""

import ipaddress
import time
from typing import Any

import httpx

from app.tools.base import ToolError

BOOTSTRAP_TTL = 24 * 3600
HEADERS = {"Accept": "application/rdap+json, application/json", "User-Agent": "TakedownHQ/0.1"}
TIMEOUT = httpx.Timeout(15.0)

# Caché en memoria del worker: registro ("dns", "ipv4", "ipv6") → (instante, servicios).
_bootstrap: dict[str, tuple[float, list[tuple[list[str], list[str]]]]] = {}


def client() -> httpx.Client:
    return httpx.Client(timeout=TIMEOUT, headers=HEADERS, follow_redirects=True)


def _services(http: httpx.Client, registry: str) -> list[tuple[list[str], list[str]]]:
    cached = _bootstrap.get(registry)
    if cached and time.monotonic() - cached[0] < BOOTSTRAP_TTL:
        return cached[1]
    url = f"https://data.iana.org/rdap/{registry}.json"
    try:
        data = http.get(url).raise_for_status().json()
    except httpx.HTTPError as e:
        raise ToolError(f"No se pudo descargar el bootstrap RDAP de IANA ({registry}): {e}") from e
    services = [(entries, urls) for entries, urls in data["services"]]
    _bootstrap[registry] = (time.monotonic(), services)
    return services


def _prefer_https(urls: list[str]) -> str:
    return next((u for u in urls if u.startswith("https://")), urls[0]).rstrip("/")


def domain_base(http: httpx.Client, tld: str) -> str | None:
    """URL base del servidor RDAP del TLD, o None si no publica RDAP."""
    for tlds, urls in _services(http, "dns"):
        if tld.lower() in (t.lower() for t in tlds):
            return _prefer_https(urls)
    return None


# Caché en memoria del worker: TLD → (instante, operador del registro).
_registries: dict[str, tuple[float, dict[str, str | None]]] = {}


def tld_registry(http: httpx.Client, tld: str) -> dict[str, str | None]:
    """Operador del registro del TLD según el RDAP de IANA: {name, url}. IANA no publica contactos
    de abuso de los registros (solo administrativo y técnico, a menudo personas), así que no se
    devuelven: el canal de abuso del registro se añade a mano en el catálogo."""
    tld = tld.lower()
    cached = _registries.get(tld)
    if cached and time.monotonic() - cached[0] < BOOTSTRAP_TTL:
        return cached[1]
    try:
        res = http.get(f"https://rdap.iana.org/domain/{tld}")
    except httpx.HTTPError as e:
        raise ToolError(f"No se pudo consultar el RDAP de IANA para .{tld}: {e}") from e
    if res.status_code != 200:
        raise ToolError(f"El RDAP de IANA respondió HTTP {res.status_code} para .{tld}")
    data = res.json()
    registrant = find_entity(data.get("entities", []), "registrant")
    url = next(
        (
            link.get("href")
            for link in data.get("links", [])
            if link.get("href") and "iana.org" not in link["href"]
        ),
        None,
    )
    info = {"name": vcard(registrant, "fn") if registrant else None, "url": url}
    _registries[tld] = (time.monotonic(), info)
    return info


def ip_base(http: httpx.Client, ip: str) -> str | None:
    """URL base del RIR (RIPE, ARIN…) responsable de la IP, por el prefijo más específico."""
    addr = ipaddress.ip_address(ip)
    best: tuple[int, str] | None = None
    for prefixes, urls in _services(http, "ipv4" if addr.version == 4 else "ipv6"):
        for prefix in prefixes:
            net = ipaddress.ip_network(prefix, strict=False)
            if addr in net and (best is None or net.prefixlen > best[0]):
                best = (net.prefixlen, _prefer_https(urls))
    return best[1] if best else None


def vcard(entity: dict[str, Any], key: str) -> str | None:
    """Primer valor no vacío de `key` (fn, email, tel…) en el vCard de una entidad."""
    for item in (entity.get("vcardArray") or [None, []])[1]:
        if item[0] == key and item[3]:
            value = str(item[3])
            return value.removeprefix("tel:").removeprefix("mailto:")
    return None


def find_entity(entities: list[dict[str, Any]], role: str) -> dict[str, Any] | None:
    """Primera entidad con `role`, buscando también en entidades anidadas."""
    for entity in entities:
        if role in entity.get("roles", []):
            return entity
    for entity in entities:
        found = find_entity(entity.get("entities", []), role)
        if found:
            return found
    return None


def find_entities(entities: list[dict[str, Any]], role: str) -> list[dict[str, Any]]:
    """Todas las entidades con `role`, primero las de primer nivel y luego las anidadas."""
    found = [e for e in entities if role in e.get("roles", [])]
    for entity in entities:
        found += [e for e in find_entities(entity.get("entities", []), role) if e not in found]
    return found


def abuse_contact(entities: list[dict[str, Any]]) -> tuple[str | None, str | None]:
    """(email, teléfono) del contacto de abuso, si lo hay."""
    entity = find_entity(entities, "abuse")
    if entity is None:
        return None, None
    return vcard(entity, "email"), vcard(entity, "tel")
