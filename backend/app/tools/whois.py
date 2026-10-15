"""Consulta WHOIS de dominios mediante RDAP (RFC 9082/9083), el sucesor estructurado de WHOIS.

El servidor RDAP de cada TLD se obtiene del bootstrap de IANA (https://data.iana.org/rdap/dns.json).
"""

from datetime import datetime
from typing import Any

import httpx

from app.models.asset import AssetType
from app.tools import rdap
from app.tools.base import AssetSnapshot, DefaultConfig, Tool, ToolError, ToolResult
from app.tools.domains import is_ip, target_host


def _candidates(domain: str) -> list[str]:
    """Dominio y sus padres hasta el TLD+1: login.ejemplo.co.uk → [login.ejemplo.co.uk, ejemplo.co.uk, co.uk]."""
    labels = domain.split(".")
    return [".".join(labels[i:]) for i in range(len(labels) - 1)]


def _event(data: dict[str, Any], action: str) -> str | None:
    for event in data.get("events", []):
        if event.get("eventAction") == action:
            return event.get("eventDate")
    return None


def _parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _iana_id(entity: dict[str, Any]) -> str | None:
    for public_id in entity.get("publicIds", []):
        if "iana" in str(public_id.get("type", "")).lower():
            return str(public_id.get("identifier"))
    return None


def fetch_domain(client: httpx.Client, domain: str) -> tuple[str, str, dict[str, Any]]:
    """(servidor RDAP, dominio encontrado, respuesta RDAP) del dominio o, para subdominios, del
    primer padre registrado. Lanza ToolError si el TLD no tiene RDAP o el dominio no existe."""
    tld = domain.rsplit(".", 1)[-1]
    base = rdap.domain_base(client, tld)
    if not base:
        raise ToolError(f"El TLD .{tld} no publica servicio RDAP en IANA")
    for candidate in _candidates(domain):
        try:
            res = client.get(f"{base}/domain/{candidate}")
        except httpx.HTTPError as e:
            raise ToolError(f"Error consultando {base}: {e}") from e
        # 404: no registrado. Algunos registros responden 400/422 a subdominios.
        if res.status_code in (400, 404, 422):
            continue
        if res.status_code != 200:
            raise ToolError(f"{base} respondió HTTP {res.status_code}")
        return base, candidate, res.json()
    raise ToolError(f"{domain} no aparece registrado en {base}")


class WhoisTool(Tool):
    key = "whois"
    name = "WHOIS (RDAP)"
    description = (
        "Consulta el registro del dominio vía RDAP y rellena la fecha de creación WHOIS, el "
        "registrador, su IANA ID y su contacto de abuso, y el operador del registro del TLD "
        "(IANA). Guarda además expiración, estado y nameservers. En URLs, consulta el dominio "
        "de la URL."
    )
    asset_types = frozenset({AssetType.DOMAIN, AssetType.URL})
    writes = (
        "whois_created_at",
        "registrar",
        "registrar_iana_id",
        "registrar_abuse_email",
        "registrar_abuse_phone",
        "registry_name",
        "registry_url",
    )
    default_config = DefaultConfig(enabled=True, trigger_on_create=True)

    def run(
        self, asset: AssetSnapshot, settings: dict[str, Any], params: dict[str, Any]
    ) -> ToolResult:
        domain = target_host(asset.type, asset.value)
        if not domain or is_ip(domain):
            return ToolResult(output={"note": "El host de la URL es una IP: WHOIS no aplica"})
        tld = domain.rsplit(".", 1)[-1]
        with rdap.client() as client:
            # Operador del registro del TLD (IANA): también para TLD sin RDAP de dominios (.es…).
            try:
                registry = rdap.tld_registry(client, tld)
            except ToolError:
                registry = {"name": None, "url": None}
            registry_changes = {
                f"registry_{k}": v.strip()[:255] for k, v in registry.items() if v
            }
            try:
                base, candidate, data = fetch_domain(client, domain)
            except ToolError as e:
                if not registry_changes:
                    raise
                # Sin RDAP del dominio (TLD sin servicio, no registrado…): al menos el registro.
                return ToolResult(
                    changes=registry_changes,
                    output={"domain": domain, "registry": registry["name"], "error": str(e)},
                )

        entity = rdap.find_entity(data.get("entities", []), "registrar")
        registrar = (rdap.vcard(entity, "fn") or entity.get("handle")) if entity else None
        iana_id = _iana_id(entity) if entity else None
        abuse_email, abuse_phone = (
            rdap.abuse_contact(entity.get("entities", [])) if entity else (None, None)
        )
        created = _parse_date(_event(data, "registration"))
        output = {
            "domain": data.get("ldhName", candidate).lower(),
            "rdap_server": base,
            "registrar": registrar,
            "registrar_iana_id": iana_id,
            "registrar_abuse_email": abuse_email,
            "registrar_abuse_phone": abuse_phone,
            "created": _event(data, "registration"),
            "expires": _event(data, "expiration"),
            "updated": _event(data, "last changed"),
            "status": data.get("status", []),
            "registry": registry["name"],
            "nameservers": sorted(
                ns["ldhName"].lower() for ns in data.get("nameservers", []) if ns.get("ldhName")
            ),
        }
        changes: dict[str, Any] = {}
        if created:
            changes["whois_created_at"] = created
        for field, value in (
            ("registrar", registrar),
            ("registrar_iana_id", iana_id),
            ("registrar_abuse_email", abuse_email and abuse_email.lower()),
            ("registrar_abuse_phone", abuse_phone),
        ):
            if value:
                changes[field] = value.strip()[:255]
        changes.update(registry_changes)
        return ToolResult(changes=changes, output=output)
