"""Utilidades de nombres de dominio compartidas por las herramientas y los servicios."""

import ipaddress
from urllib.parse import urlsplit

from app.models.asset import AssetType

# Segundos niveles habituales bajo ccTLD (ejemplo.co.uk, ejemplo.com.br…).
_COMMON_SLDS = {"co", "com", "net", "org", "gov", "gob", "edu", "ac", "nom"}


def registrable_domain(host: str) -> str:
    """Aproximación al dominio registrado de un host, sin lista de sufijos públicos."""
    labels = host.lower().rstrip(".").split(".")
    if len(labels) >= 3 and len(labels[-1]) == 2 and labels[-2] in _COMMON_SLDS:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def is_ipv6(host: str) -> bool:
    try:
        return ipaddress.ip_address(host).version == 6
    except ValueError:
        return False


def target_host(asset_type: AssetType, value: str) -> str | None:
    """Host sobre el que trabajan las herramientas de dominio: el propio dominio o el host de una
    URL (en minúsculas y punycode; puede ser una IP). Nulo para el resto de tipos."""
    if asset_type == AssetType.DOMAIN:
        return value
    if asset_type != AssetType.URL:
        return None
    host = (urlsplit(value).hostname or "").rstrip(".")
    if not host or is_ip(host):
        return host or None
    try:
        return host.encode("idna").decode("ascii")
    except UnicodeError:
        return host


def in_domains(host: str, domains: list[str]) -> str | None:
    """El dominio de `domains` que contiene a `host` (él mismo o un padre), si lo hay."""
    host = host.lower().rstrip(".")
    return next((d for d in domains if host == d or host.endswith(f".{d}")), None)
