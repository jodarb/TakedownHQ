"""Hosting de un dominio o una IP: IPs (A/AAAA si es dominio), ASN (Team Cymru) y red con su
contacto de abuso (RDAP del RIR correspondiente). Marca las IPs de CDN conocidos, que ocultan el
hosting real."""

import ipaddress
from typing import Any

import dns.exception
import dns.resolver
import dns.reversename
import httpx

from app.core.config import settings as app_settings
from app.models.asset import AssetType
from app.tools import rdap
from app.tools.base import AssetSnapshot, DefaultConfig, Tool, ToolError, ToolResult
from app.tools.domains import is_ip, target_host
from app.tools.providers import CDN_BY_ASN

MAX_IPS = 8


def _resolver() -> dns.resolver.Resolver:
    resolver = dns.resolver.Resolver(configure=False)
    resolver.nameservers = app_settings.dns_resolvers
    resolver.lifetime = 10.0
    return resolver


def _txt(resolver: dns.resolver.Resolver, name: str) -> str | None:
    try:
        answer = resolver.resolve(name, "TXT")
    except (
        dns.resolver.NXDOMAIN,
        dns.resolver.NoAnswer,
        dns.exception.Timeout,
        dns.resolver.NoNameservers,
    ):
        return None
    for record in answer:
        return b"".join(record.strings).decode("utf-8", "replace")
    return None


def _asn(resolver: dns.resolver.Resolver, ip: str) -> tuple[int | None, str | None]:
    """(ASN, nombre del AS) vía el servicio DNS de Team Cymru."""
    addr = ipaddress.ip_address(ip)
    reverse = dns.reversename.from_address(ip).to_text().removesuffix(".")
    zone = "origin.asn.cymru.com" if addr.version == 4 else "origin6.asn.cymru.com"
    suffix = ".in-addr.arpa" if addr.version == 4 else ".ip6.arpa"
    origin = _txt(resolver, f"{reverse.removesuffix(suffix)}.{zone}")
    if not origin:
        return None, None
    try:
        asn = int(origin.split("|")[0].strip().split()[0])
    except (ValueError, IndexError):
        return None, None
    # «13335 | US | arin | 2010-07-14 | CLOUDFLARENET - Cloudflare, Inc., US»
    info = _txt(resolver, f"AS{asn}.asn.cymru.com")
    name = info.split("|")[-1].strip() if info else None
    return asn, name


def _is_maintainer(entity: dict[str, Any]) -> bool:
    """Objeto *maintainer* de RIPE (p. ej. «RAIOLANETWORKS-MNT»): la cuenta técnica con la que la
    empresa gestiona sus objetos, no la organización. RDAP lo da como `registrant` cuando el bloque
    no tiene objeto de organización (habitual en IPv6)."""
    handle = str(entity.get("handle") or "")
    name = rdap.vcard(entity, "fn") or ""
    return handle.upper().endswith("-MNT") or name.upper().endswith("-MNT")


def _org(entities: list[dict[str, Any]]) -> str | None:
    """Nombre de la organización titular de la red: el `registrant` de tipo organización (vCard
    `kind: org`) o, si no lo hay, el primero que no sea un *maintainer*."""
    registrants = [e for e in rdap.find_entities(entities, "registrant") if not _is_maintainer(e)]
    orgs = [e for e in registrants if rdap.vcard(e, "kind") == "org"]
    for entity in orgs + registrants:
        name = rdap.vcard(entity, "fn")
        if name:
            return name.strip()
    return None


def as_org(as_name: str | None) -> str | None:
    """Organización a partir del nombre del AS de Team Cymru:
    «RaiolaNetworks - Raiola Networks S.L., ES» → «Raiola Networks S.L.»."""
    if not as_name:
        return None
    name = as_name.split(" - ", 1)[-1].strip()
    head, _, country = name.rpartition(",")
    if head and len(country.strip()) == 2 and country.strip().isupper():
        name = head.strip()
    return name or None


def _network(http: httpx.Client, ip: str) -> dict[str, Any]:
    base = rdap.ip_base(http, ip)
    if not base:
        return {}
    try:
        res = http.get(f"{base}/ip/{ip}")
    except httpx.HTTPError:
        return {}
    if res.status_code != 200:
        return {}
    data = res.json()
    entities = data.get("entities", [])
    abuse_email, _ = rdap.abuse_contact(entities)
    cidrs = data.get("cidr0_cidrs") or []
    cidr = (
        f"{cidrs[0].get('v4prefix') or cidrs[0].get('v6prefix')}/{cidrs[0].get('length')}"
        if cidrs
        else None
    )
    return {
        "network": data.get("name"),
        "org": _org(entities),
        "country": data.get("country"),
        "cidr": cidr,
        "abuse_email": abuse_email.lower() if abuse_email else None,
        "rir": base,
    }


class HostingTool(Tool):
    key = "hosting"
    name = "Hosting (IP/ASN)"
    description = (
        "Obtiene el ASN, la red, la organización, el país y el contacto de abuso (RDAP del RIR) "
        "de la IP o de las IPs del dominio (en URLs, del host de la URL). Detecta si pertenecen a "
        "un CDN que oculta el hosting real."
    )
    asset_types = frozenset({AssetType.DOMAIN, AssetType.URL, AssetType.IP})
    writes = ("hosting",)
    default_config = DefaultConfig(enabled=True, trigger_on_create=True)

    def run(
        self, asset: AssetSnapshot, settings: dict[str, Any], params: dict[str, Any]
    ) -> ToolResult:
        resolver = _resolver()
        name = asset.value if asset.type == AssetType.IP else target_host(asset.type, asset.value)
        if not name:
            raise ToolError("El activo no tiene un host que analizar")
        ips: list[str] = [name] if is_ip(name) else []
        for rtype in () if ips else ("A", "AAAA"):
            try:
                answer = resolver.resolve(name, rtype)
                ips += sorted(r.to_text() for r in answer)
            except dns.resolver.NXDOMAIN:
                return ToolResult(
                    changes={"hosting": []},
                    output={"status": "NXDOMAIN: el dominio no existe"},
                )
            except dns.resolver.NoAnswer:
                continue
            except (dns.exception.Timeout, dns.resolver.NoNameservers) as e:
                raise ToolError(f"No se pudieron resolver las IPs ({rtype}): {e}") from e

        if not ips:
            return ToolResult(changes={"hosting": []}, output={"status": "Sin direcciones IP"})

        entries: list[dict[str, Any]] = []
        with rdap.client() as http:
            for ip in ips[:MAX_IPS]:
                asn, as_name = _asn(resolver, ip)
                cdn = CDN_BY_ASN.get(asn) if asn else None
                entry: dict[str, Any] = {
                    "ip": ip,
                    "asn": asn,
                    "as_name": as_name,
                    **_network(http, ip),
                    "cdn": cdn,
                }
                # Sin organización en RDAP (o solo un *maintainer*): la del nombre del AS.
                entry["org"] = entry.get("org") or as_org(as_name)
                # Texto corto para el registro de cambios y la UI.
                entry["label"] = " · ".join(
                    filter(None, [ip, f"AS{asn}" if asn else None, entry.get("org") or as_name])
                )
                entries.append(entry)

        output: dict[str, Any] = {
            "status": f"{len(ips)} IP" + ("s" if len(ips) != 1 else ""),
            "ips": [e["label"] for e in entries],
            "cdn": sorted({e["cdn"] for e in entries if e["cdn"]}),
            "abuse": sorted({e["abuse_email"] for e in entries if e.get("abuse_email")}),
        }
        if len(ips) > MAX_IPS:
            output["partial"] = f"Solo se analizan las primeras {MAX_IPS} de {len(ips)} IPs"
        return ToolResult(changes={"hosting": entries}, output=output)
