"""Vías de takedown sugeridas para un activo. Se calculan al consultarlas (no se guardan) a partir
de sus propiedades (las que rellenan WHOIS, DNS y Hosting), su naturaleza y el catálogo de
proveedores. Son recomendaciones ordenadas por prioridad. En dominios se proponen siempre el
registrador, el hosting (o CDN) y el proveedor DNS identificados; el resto de vías, solo si tienen un
canal de reporte del proveedor (del catálogo o de las herramientas), y las demás se devuelven aparte.

Naturaleza (solo la fija el analista; nunca se deduce):
- Registro malicioso: primero el registrador, que suspende el dominio.
- Sitio comprometido: primero CDN/hosting; el registrador, al final.
- Abuso de un servicio: primero el servicio o plataforma que aloja el contenido.
- Sin fijar (indeterminada): registrador primero y CDN/hosting justo detrás.
En todos los casos, un CDN va antes que el hosting que oculta, y las vías de bloqueo se proponen
siempre en paralelo.
"""

import re
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.scope import FULL, ClientScope
from app.models.asset import Asset, AssetNature, AssetType
from app.models.provider import Provider, ProviderKind
from app.schemas.provider import ProviderChannel, ProviderCreate, ProviderMatchRules
from app.schemas.takedown import TakedownChannel, TakedownContext, TakedownRoute, TakedownRoutes
from app.services import provider_service, settings_service
from app.tools.domains import is_ip, registrable_domain
from app.tools.platforms import known_platform
from app.tools.providers import IANA_TLD_PREFIX, ICANN_COMPLAINT, Channel, iana_tld_page

# Solo informativo (aviso de «registro reciente» en la UI): no cambia la naturaleza ni el orden. Se
# configura en Configuración → General (`AppSettings.recent_registration_days`); este es el valor
# por defecto, el que se usa sin BD (tests del motor de vías).
RECENT_DAYS = 90

ROUTE_ORDER = [
    "platform",
    "cdn",
    "registrar",
    "hosting",
    "domain",
    "dns",
    "mail",
    "registry",
    "blocklist",
]


# --- Utilidades ---------------------------------------------------------------------------


def _matches_suffix(host: str, suffixes: list[str]) -> bool:
    host = host.lower().rstrip(".")
    return any(host == s or host.endswith(f".{s}") for s in suffixes)


def _host_of(value: str) -> str | None:
    if "://" in value:
        return urlsplit(value).hostname
    if "@" in value:
        return value.rsplit("@", 1)[1].lower()
    return None


# Formas jurídicas y sufijos técnicos que no distinguen a una empresa («S.L.», «Inc», «-MNT»…).
_NAME_NOISE = {
    "sl", "slu", "sa", "sau", "sll", "inc", "llc", "ltd", "limited", "gmbh", "ag", "bv", "nv",
    "srl", "spa", "sas", "sarl", "corp", "corporation", "co", "company", "plc", "pty", "oy", "ab",
    "as", "mnt", "the",
}  # fmt: skip


def name_key(name: str) -> str:
    """Clave para comparar nombres de proveedor: «Raiola Networks S.L.», «RAIOLANETWORKS-MNT» y
    «raiolanetworks.es» dan todos «raiolanetworks»."""
    n = name.lower().strip()
    if " " not in n and "." in n:
        # Un dominio (p. ej. el de los NS o MX): su etiqueta principal.
        n = registrable_domain(n).split(".")[0]
    else:
        n = n.replace(".", "")
    return "".join(t for t in re.split(r"[\W_]+", n) if t and t not in _NAME_NOISE)


def _same_name(a: str, b: str) -> bool:
    if len(a) < 4 or len(b) < 4:
        return False
    return a == b or (min(len(a), len(b)) >= 6 and (a in b or b in a))


def _has_report_channel(route: TakedownRoute) -> bool:
    """Si la vía tiene un canal de reporte del propio proveedor. No cuentan la queja ante ICANN
    (escalado, no es el canal del registrador) ni los enlaces informativos (ficha del TLD en IANA,
    web del operador del registro)."""
    return any(
        not c.informational
        and c.value != ICANN_COMPLAINT.value
        and not c.value.startswith(IANA_TLD_PREFIX)
        for c in route.channels
    )


def _merge_same_provider(routes: list[TakedownRoute]) -> list[TakedownRoute]:
    """Una sola vía por proveedor del catálogo: las demás (ya ordenadas, la primera es la más
    prioritaria) se fusionan en ella, sumando su tipo, sus canales y sus notas."""
    kept: dict[Any, TakedownRoute] = {}
    result: list[TakedownRoute] = []
    for r in routes:
        main = kept.get(r.provider_id) if r.provider_id else None
        if main is None or r.via_asset_id != main.via_asset_id:
            if r.provider_id:
                kept[r.provider_id] = r
            result.append(r)
            continue
        if r.kind != main.kind and r.kind not in main.also_kinds:
            main.also_kinds.append(r.kind)
        seen = {c.value.lower() for c in main.channels}
        main.channels += [c for c in r.channels if c.value.lower() not in seen]
        main.notes += [n for n in r.notes if n not in main.notes]
        main.found_by += [f for f in r.found_by if f not in main.found_by]
    return result


# Vías que en un dominio se proponen siempre que se haya identificado el proveedor, aunque aún no
# tengan canal: registrador, hosting (o CDN / plataforma por ASN) y proveedor DNS.
_DOMAIN_CORE_KINDS = {"registrar", "hosting", "cdn", "platform", "dns"}


def _proposed(route: TakedownRoute, asset_type: AssetType) -> bool:
    if route.suggest_domain or _has_report_channel(route):
        return True
    core = {route.kind, *route.also_kinds} & _DOMAIN_CORE_KINDS
    return asset_type in (AssetType.DOMAIN, AssetType.URL) and bool(core) and bool(route.provider)


def _fixed(channel: Channel) -> TakedownChannel:
    return TakedownChannel(kind=channel.kind, value=channel.value, label=channel.label)


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


class Catalog:
    """Búsquedas sobre los proveedores activos del catálogo."""

    def __init__(self, providers: list[Provider]) -> None:
        self.providers = providers

    def _find(self, kinds: set[ProviderKind] | None, test: Callable[[dict[str, Any]], bool]):
        for p in self.providers:
            if kinds is not None and not kinds & {ProviderKind(k) for k in p.kinds}:
                continue
            if test(p.match_rules or {}):
                return p
        return None

    def by_iana(self, iana_id: str | None) -> Provider | None:
        if not iana_id:
            return None
        return self._find({ProviderKind.REGISTRAR}, lambda r: iana_id in r.get("iana_ids", []))

    def by_registrar(self, iana_id: str | None, name: str | None) -> Provider | None:
        """Registrador por IANA ID o, si no lo hay o no coincide, por nombre equivalente
        (`name_key`): así se reconoce también uno dado de alta antes de conocer su IANA ID, o un
        registrador de ccTLD, que no tiene."""
        found = self.by_iana(iana_id)
        if found or not name:
            return found
        key = name_key(name)
        if len(key) < 4:
            return None
        for p in self.providers:
            if ProviderKind.REGISTRAR.value in p.kinds and name_key(p.name) == key:
                return p
        return None

    def by_asn(self, asn: int | None, kinds: set[ProviderKind]) -> Provider | None:
        if not asn:
            return None
        return self._find(kinds, lambda r: asn in r.get("asns", []))

    def by_ns(self, host: str) -> Provider | None:
        return self._find(
            {ProviderKind.DNS}, lambda r: _matches_suffix(host, r.get("ns_suffixes", []))
        )

    def by_mx(self, host: str) -> Provider | None:
        return self._find(
            {ProviderKind.MAIL}, lambda r: _matches_suffix(host, r.get("mx_suffixes", []))
        )

    def by_host(self, host: str | None) -> Provider | None:
        if not host:
            return None
        return self._find(None, lambda r: _matches_suffix(host, r.get("host_suffixes", [])))

    def by_platform(self, name: str | None) -> Provider | None:
        if not name:
            return None
        return self._find(None, lambda r: name.strip().lower() in r.get("platforms", []))

    def by_tld(self, tld: str) -> Provider | None:
        return self._find({ProviderKind.REGISTRY}, lambda r: tld in r.get("tlds", []))

    def similar(self, names: list[str | None]) -> Provider | None:
        """Proveedor (no lista de bloqueo) cuyo nombre equivale a alguno de `names`."""
        keys = [name_key(n) for n in names if n]
        for p in self.providers:
            if ProviderKind.BLOCKLIST.value in p.kinds:
                continue
            key = name_key(p.name)
            if any(_same_name(key, k) for k in keys):
                return p
        return None

    def blocklists(self, asset_type: AssetType) -> list[Provider]:
        return [
            p
            for p in self.providers
            if ProviderKind.BLOCKLIST.value in p.kinds
            and (not p.asset_types or asset_type.value in p.asset_types)
        ]


def _channels(provider: Provider | None, *extra: TakedownChannel) -> list[TakedownChannel]:
    """Canales del catálogo (preferidos primero) seguidos de los obtenidos por RDAP, sin repetir."""
    seen: set[str] = set()
    catalog = sorted((provider.channels if provider else []), key=lambda c: not c.get("preferred"))
    result = [
        TakedownChannel(
            kind=c["kind"],
            value=c["value"],
            label=c.get("label") or f"Canal de {provider.name}",  # type: ignore[union-attr]
            preferred=bool(c.get("preferred")),
        )
        for c in catalog
    ]
    result += extra
    unique = []
    for c in result:
        if c.value.lower() not in seen:
            seen.add(c.value.lower())
            unique.append(c)
    return unique


def _suggest(
    name: str | None,
    kind: ProviderKind,
    rules: dict[str, list[Any]],
    channels: list[TakedownChannel] | None = None,
    *,
    name_only: bool = False,
) -> ProviderCreate | None:
    """Alta propuesta para un proveedor descubierto que no está en el catálogo. Solo si hay nombre
    y una regla con la que reconocerlo la próxima vez (IANA ID, ASN, sufijo, TLD…), salvo con
    `name_only` (registradores, que también se reconocen por el nombre)."""
    if not name or not (name_only or any(rules.values())):
        return None
    return ProviderCreate(
        name=name[:255],
        kinds=[kind],
        match_rules=ProviderMatchRules(**rules),
        channels=[
            ProviderChannel(kind=c.kind, value=c.value, label=c.label)
            for c in (channels or [])[:20]
        ],
    )


# Herramienta con la que se identifica cada tipo de vía; «catalog» = solo con el catálogo (por el
# TLD, la plataforma del activo o el tipo de activo). Las vías de hosting la indican al crearse.
_FOUND_BY = {
    "registrar": "whois",
    "dns": "dns",
    "mail": "dns",
    "cdn": "hosting",
    "hosting": "hosting",
    "platform": "catalog",
    "registry": "catalog",
    "blocklist": "catalog",
}


def _registry_suggestion(name: str, tld: str, url: str | None) -> ProviderCreate | None:
    """Alta propuesta del registro del TLD: nombre del operador y regla del TLD, sin canales (IANA
    no publica el de abuso); su web va en las notas para buscarlo."""
    suggestion = _suggest(name, ProviderKind.REGISTRY, {"tlds": [tld]})
    if suggestion and url:
        suggestion.notes = f"Web del operador: {url}. Añade su canal de denuncia de abuso."
    return suggestion


def _route(kind: str, priority: int, provider: Provider | None, **kwargs: Any) -> TakedownRoute:
    kwargs.setdefault("found_by", [_FOUND_BY[kind]])
    notes = list(kwargs.pop("notes", []))
    if provider and provider.notes:
        notes.append(provider.notes)
    name = kwargs.pop("name", None)
    return TakedownRoute(
        kind=kind,  # type: ignore[arg-type]
        priority=priority,
        provider=provider.name if provider else name,
        provider_id=provider.id if provider else None,
        notes=notes,
        **kwargs,
    )


def _already_listed(provider: Provider, reputation: list[dict] | None) -> dict | None:
    """Entrada de la reputación del activo (herramienta «reputation») que dice que ya está en esa
    lista de bloqueo: por el nombre del servicio o de un motor de VirusTotal que lo marca (p. ej.
    «Google Safebrowsing» o «Netcraft»)."""
    key = name_key(provider.name)
    for entry in reputation or []:
        names = [entry.get("name") or "", *(entry.get("engines") or [])]
        if any(_same_name(key, name_key(str(n))) for n in names if n):
            return entry
    return None


def _blocklist_route(
    catalog: Catalog, asset_type: AssetType, reputation: list[dict] | None = None
) -> list[TakedownRoute]:
    lists = catalog.blocklists(asset_type)
    if not lists:
        return []
    channels: list[TakedownChannel] = []
    notes: list[str] = []
    pending = []
    for p in lists:
        entry = _already_listed(p, reputation)
        if entry is None:
            pending.append(p)
            continue
        via = entry.get("name") or "Reputación"
        same = name_key(str(via)) == name_key(p.name)
        since = f" desde el {str(entry['since'])[:10]}" if entry.get("since") else ""
        notes.append(
            f"{p.name}: ya incluido{since}"
            + ("" if same else f" (según {via})")
            + ". No hace falta reportarlo."
        )
    if not pending:
        return []
    for p in pending:
        for ch in _channels(p):
            generic = ch.label in ("", f"Canal de {p.name}")
            ch.label = p.name if generic else f"{p.name} · {ch.label}"
            ch.preferred = False  # Todas son complementarias: no hay una preferida.
            channels.append(ch)
    return [
        TakedownRoute(
            kind="blocklist",
            priority=99,
            provider=None,
            reason=(
                "No retiran el contenido, pero lo bloquean en navegadores y filtros mientras se "
                "tramita la retirada. Conviene usarlas siempre."
            ),
            channels=channels,
            complementary=True,
            found_by=["catalog", "reputation"] if notes else ["catalog"],
            notes=notes,
        )
    ]


# --- Infraestructura (dominios e IPs) -----------------------------------------------------


def _hosting_routes(
    asset: Asset, catalog: Catalog, nature: AssetNature | None
) -> tuple[list[TakedownRoute], list[str]]:
    """Vías de CDN, hosting y plataforma a partir de `asset.hosting`; devuelve también los CDN."""
    hosting = asset.hosting or []
    infra = {ProviderKind.CDN, ProviderKind.HOSTING, ProviderKind.PLATFORM}
    hosting_first = nature in (AssetNature.COMPROMISED, AssetNature.PLATFORM_ABUSE)
    cdn_rank = 1 if hosting_first or (nature is None and asset.type == AssetType.IP) else 2
    host_rank = 1 if hosting_first or asset.type == AssetType.IP else 3 if nature else 2

    groups: dict[str, dict[str, Any]] = {}
    for h in hosting:
        provider = catalog.by_asn(h.get("asn"), infra)
        is_cdn = bool(h.get("cdn")) or bool(provider and ProviderKind.CDN.value in provider.kinds)
        is_platform = (
            bool(provider and ProviderKind.PLATFORM.value in provider.kinds) and not is_cdn
        )
        kind = "cdn" if is_cdn else "platform" if is_platform else "hosting"
        name = (
            provider.name
            if provider
            else h.get("cdn") or h.get("org") or h.get("as_name") or h["ip"]
        )
        group = groups.setdefault(
            f"{kind}|{name}", {"kind": kind, "name": name, "provider": provider, "entries": []}
        )
        group["entries"].append(h)

    routes: list[TakedownRoute] = []
    cdns: list[str] = []
    for g in groups.values():
        entries = g["entries"]
        abuse = [
            TakedownChannel(kind="email", value=e, label="Contacto de abuso de la red (RDAP)")
            for e in sorted({h["abuse_email"] for h in entries if h.get("abuse_email")})
        ]
        asn = entries[0].get("asn")
        summary = ([f"AS{asn}"] if asn else []) + [_plural(len(entries), "IP")]
        suggestion = (
            None
            if g["provider"]
            else _suggest(
                g["name"],
                ProviderKind(g["kind"]),
                {"asns": sorted({h["asn"] for h in entries if h.get("asn")})},
                abuse,
            )
        )
        if g["kind"] == "cdn":
            cdns.append(g["name"])
            routes.append(
                _route(
                    "cdn",
                    cdn_rank,
                    g["provider"],
                    name=g["name"],
                    reason=(
                        f"Las IPs son de {g['name']}, que oculta el hosting real. Denunciar al CDN "
                        "hace que reenvíe la queja al origen y puede revelar su IP."
                    ),
                    channels=_channels(g["provider"], *abuse),
                    notes=summary,
                    suggest_provider=suggestion,
                    found_by=["hosting"],
                )
            )
        else:
            reason = (
                "Servicio de terceros que aloja el contenido: puede retirarlo sin afectar a otros."
                if g["kind"] == "platform"
                else "Aloja el contenido: puede retirarlo aunque el dominio siga activo."
            )
            if nature == AssetNature.COMPROMISED:
                reason += " Es la vía principal para un sitio legítimo comprometido."
            routes.append(
                _route(
                    g["kind"],
                    host_rank,
                    g["provider"],
                    name=g["name"],
                    reason=reason,
                    channels=_channels(g["provider"], *abuse),
                    notes=summary,
                    suggest_provider=suggestion,
                    found_by=["hosting"],
                )
            )
    return routes, cdns


def _missing_tools(asset: Asset, host: str | None = None) -> list[str]:
    """Herramientas de dominio que aún no han dejado datos (en una URL con IP, solo Hosting)."""
    checks = [("whois", asset.registrar), ("dns", asset.dns_records), ("hosting", asset.hosting)]
    if host and is_ip(host):
        checks = checks[2:]
    return [key for key, value in checks if value is None]


def _has_domain_data(asset: Asset) -> bool:
    """La URL tiene datos propios de las herramientas de dominio (WHOIS, DNS u Hosting)."""
    return any(v is not None for v in (asset.registrar, asset.dns_records, asset.hosting))


def _domain_routes(
    asset: Asset, catalog: Catalog, nature: AssetNature | None, domain: str | None = None
) -> tuple[list[TakedownRoute], TakedownContext, list[str]]:
    """Vías de un dominio a partir de los datos de las herramientas. `domain` es el host cuando el
    activo es una URL (con sus propios datos de WHOIS, DNS y Hosting)."""
    domain = domain or asset.value
    tld = domain.rsplit(".", 1)[-1]
    missing = _missing_tools(asset, domain)
    age_days = (datetime.now(UTC) - asset.whois_created_at).days if asset.whois_created_at else None
    resolves = None if asset.dns_records is None else bool(asset.dns_records)

    routes, cdns = _hosting_routes(asset, catalog, nature)

    # Registrador
    registrar = catalog.by_registrar(asset.registrar_iana_id, asset.registrar)
    rdap_channels = []
    if asset.registrar_abuse_email:
        rdap_channels.append(
            TakedownChannel(
                kind="email", value=asset.registrar_abuse_email, label="Contacto de abuso (RDAP)"
            )
        )
    if asset.registrar_abuse_phone:
        rdap_channels.append(
            TakedownChannel(
                kind="phone", value=asset.registrar_abuse_phone, label="Teléfono de abuso (RDAP)"
            )
        )
    if asset.registrar_iana_id:
        rdap_channels.append(_fixed(ICANN_COMPLAINT))
    age = f"Dominio creado hace {age_days} días" if age_days is not None else "Dominio"
    if nature == AssetNature.MALICIOUS_REGISTRATION:
        rank = 1
        reason = f"{age}, registrado con fines maliciosos: el registrador puede suspenderlo entero."
    elif nature in (AssetNature.COMPROMISED, AssetNature.PLATFORM_ABUSE):
        rank = 4
        reason = (
            f"{age}: si es legítimo y está comprometido o abusado, el registrador rara vez lo "
            "suspende. Úsalo solo si el dominio en sí es malicioso o como escalado."
        )
    else:
        rank = 1
        reason = (
            "Suspende el dominio entero. Sin naturaleza fijada no se sabe si es un registro "
            "malicioso o un sitio comprometido: fíjala en la cabecera del activo para afinar el "
            "orden."
        )
    if resolves is False:
        reason += " Ahora mismo no resuelve: la suspensión evita que vuelva a activarse."
    routes.append(
        _route(
            "registrar",
            rank,
            registrar,
            name=asset.registrar,
            reason=reason,
            channels=_channels(registrar, *rdap_channels),
            notes=[f"IANA Registrar ID {asset.registrar_iana_id}"]
            if asset.registrar_iana_id
            else [],
            suggest_provider=None
            if registrar
            else _suggest(
                asset.registrar,
                ProviderKind.REGISTRAR,
                {"iana_ids": [asset.registrar_iana_id] if asset.registrar_iana_id else []},
                # Solo los contactos propios del registrador (RDAP), no la queja ante ICANN.
                [c for c in rdap_channels if c.kind in ("email", "phone")],
                # Aunque aún no haya IANA ID ni canal: se reconoce por el nombre y el canal se
                # completa después (en el catálogo o al relanzar WHOIS).
                name_only=True,
            ),
        )
    )

    # DNS y correo de terceros (secundarias)
    records = asset.dns_records or {}
    own = registrable_domain(domain)
    for kind, rtype, finder, rule, reason in (
        (
            "dns",
            "NS",
            catalog.by_ns,
            "ns_suffixes",
            "Sirve la zona DNS del dominio: puede retirarla si el registrador o el hosting no actúan.",
        ),
        (
            "mail",
            "MX",
            catalog.by_mx,
            "mx_suffixes",
            "Gestiona el correo del dominio: relevante si se usa para phishing por email o para "
            "recibir credenciales.",
        ),
    ):
        hosts = [v.split()[-1] for v in records.get(rtype, []) if v.split()]
        by_provider: dict[str, tuple[Provider | None, set[str]]] = {}
        for host in hosts:
            if registrable_domain(host) == own:
                continue
            provider = finder(host)
            key = provider.name if provider else registrable_domain(host)
            by_provider.setdefault(key, (provider, set()))[1].add(registrable_domain(host))
        for key, (provider, bases) in by_provider.items():
            routes.append(
                _route(
                    kind,
                    5,
                    provider,
                    name=key,
                    reason=reason,
                    channels=_channels(provider),
                    notes=[]
                    if provider
                    else [f"{', '.join(sorted(bases))}: no está en el catálogo"],
                    suggest_provider=None
                    if provider
                    else _suggest(key, ProviderKind(kind), {rule: sorted(bases)}),
                )
            )

    # Registro del TLD (escalado). El operador lo identifica WHOIS (IANA), pero su canal de abuso
    # solo puede venir del catálogo: IANA no lo publica.
    registry = catalog.by_tld(tld)
    registry_name = asset.registry_name or f"Registro de .{tld}"
    info = [
        TakedownChannel(
            kind="web",
            value=iana_tld_page(tld).value,
            label=iana_tld_page(tld).label,
            informational=True,
        )
    ]
    if asset.registry_url:
        info.append(
            TakedownChannel(
                kind="web",
                value=asset.registry_url,
                label="Web del operador del registro (busca su canal de abuso)",
                informational=True,
            )
        )
    routes.append(
        _route(
            "registry",
            6,
            registry,
            name=registry_name,
            reason=(
                "Escalado si el registrador no responde. En muchos ccTLD el propio registro "
                "atiende el abuso directamente."
            ),
            channels=_channels(registry, *info),
            suggest_provider=None
            if registry
            else _registry_suggestion(registry_name, tld, asset.registry_url),
        )
    )

    context = TakedownContext(
        nature=nature,
        domain_age_days=age_days,
        resolves=resolves,
        behind_cdn=cdns,
    )
    return routes, context, missing


# --- Activos que dependen de un dominio o de una plataforma -------------------------------

PLATFORM_REASONS = {
    AssetType.URL: "La URL está en un servicio de {name}: puede retirar ese contenido concreto.",
    AssetType.DOMAIN: "El dominio es un sitio alojado en {name}: puede retirarlo directamente.",
    AssetType.SOCIAL_PROFILE: "{name} puede suspender el perfil por suplantación o fraude.",
    AssetType.SOCIAL_POST: "{name} puede retirar la publicación o el anuncio.",
    AssetType.MOBILE_APP: "{name} puede retirar la app de su tienda.",
    AssetType.MARKETPLACE_LISTING: "{name} puede retirar el anuncio y bloquear al vendedor.",
    AssetType.PHONE: "{name} puede bloquear la cuenta asociada al número.",
    AssetType.EMAIL: "{name} gestiona el buzón: puede cerrarlo.",
    AssetType.OTHER: "{name} puede retirar el contenido.",
}


async def _linked_domain(db: AsyncSession, host: str, scope: ClientScope) -> Asset | None:
    """Activo de tipo dominio registrado para el host o alguno de sus padres (el más específico),
    entre los que ve el usuario."""
    labels = host.lower().rstrip(".").split(".")
    candidates = [".".join(labels[i:]) for i in range(len(labels) - 1)]
    result = await db.execute(
        scope.where(
            select(Asset).where(Asset.type == AssetType.DOMAIN, Asset.value.in_(candidates))
        )
    )
    found = {a.value: a for a in result.scalars().all()}
    return next((found[c] for c in candidates if c in found), None)


def _platform_suffixes(host: str | None) -> list[str]:
    """Regla para dar de alta la plataforma de un host: el dominio del servicio si es una
    plataforma conocida (drive.google.com, no google.com, que abarcaría todo Google); si no, el
    dominio registrado."""
    if not host:
        return []
    known = known_platform(host)
    return [known.suffix] if known else [registrable_domain(host)]


def _domain_platform_routes(asset: Asset, catalog: Catalog) -> list[TakedownRoute]:
    """Dominio alojado en una plataforma (banco.netlify.app): la plataforma va primero, antes que
    el registrador del dominio de la plataforma. Sale si el activo tiene «Plataforma» o su dominio
    es de un proveedor del catálogo o de una plataforma conocida."""
    host = asset.value
    platform = catalog.by_platform(asset.platform) or catalog.by_host(host)
    known = known_platform(host) if not platform else None
    name = platform.name if platform else asset.platform or (known.name if known else None)
    if not name:
        return []
    if platform:
        reason = PLATFORM_REASONS[AssetType.DOMAIN].format(name=platform.name)
    else:
        reason = (
            f"El dominio es un sitio alojado en {name}, que no está en el catálogo de proveedores: "
            "añádelo con su canal de denuncia para completar esta vía."
        )
    return [
        _route(
            "platform",
            0,
            platform,
            name=name,
            reason=reason,
            channels=_channels(platform),
            suggest_provider=None
            if platform
            else _suggest(
                name,
                ProviderKind.PLATFORM,
                {"platforms": [name], "host_suffixes": _platform_suffixes(host)},
            ),
        )
    ]


async def _dependent_routes(
    db: AsyncSession, asset: Asset, catalog: Catalog, scope: ClientScope
) -> tuple[list[TakedownRoute], TakedownContext, list[str]]:
    host = _host_of(asset.value)
    platform = catalog.by_platform(asset.platform) or catalog.by_host(host)
    # Plataforma conocida (lista integrada) que aún no está en el catálogo: en URLs también lleva su
    # vía de plataforma, con la propuesta de alta.
    known = known_platform(host) if asset.type == AssetType.URL and not platform else None
    routes: list[TakedownRoute] = []
    if platform or asset.type != AssetType.URL or asset.platform or known:
        name = platform.name if platform else asset.platform or (known.name if known else None)
        if platform:
            reason = PLATFORM_REASONS[asset.type].format(name=platform.name)
        elif name:
            reason = (
                f"«{name}» no está en el catálogo de proveedores: añádelo con su canal de denuncia "
                "para completar esta vía."
            )
        else:
            reason = (
                "Indica la plataforma del activo (o añádela al catálogo) para saber a quién "
                "dirigir la denuncia."
            )
        if platform or name or asset.type != AssetType.EMAIL:
            routes.append(
                _route(
                    "platform",
                    1,
                    platform,
                    name=name,
                    reason=reason,
                    channels=_channels(platform),
                    suggest_provider=None
                    if platform
                    else _suggest(
                        name,
                        ProviderKind.PLATFORM,
                        {
                            "platforms": [name] if name else [],
                            "host_suffixes": _platform_suffixes(host),
                        },
                    ),
                )
            )

    # URLs y correos: vías del dominio (con los datos propios de la URL, del dominio si es un activo
    # registrado) o sugerencia de registrarlo.
    missing: list[str] = []
    if host and asset.type in (AssetType.URL, AssetType.EMAIL) and not platform:
        if asset.type == AssetType.URL and _has_domain_data(asset):
            domain_routes, context, missing = _domain_routes(asset, catalog, asset.nature, host)
            return routes + domain_routes, context, missing
        if asset.type == AssetType.URL:
            missing = _missing_tools(asset, host)
        domain_asset = await _linked_domain(db, host, scope)
        if domain_asset:
            nature = asset.nature or domain_asset.nature
            domain_routes, _, _ = _domain_routes(domain_asset, catalog, nature)
            for r in domain_routes:
                r.priority += 1
                r.via_asset_id = domain_asset.id
                r.via_asset_value = domain_asset.value
            routes += domain_routes
        elif not known:
            # En una plataforma conocida (drive.google.com) no se propone registrar su dominio:
            # sería registrar google.com como activo.
            base = registrable_domain(host)
            routes.append(
                TakedownRoute(
                    kind="domain",
                    priority=2,
                    provider=None,
                    reason=(
                        "El dominio de la URL no está registrado como activo. Regístralo para "
                        "obtener su registrador, hosting y el resto de vías del dominio."
                    ),
                    channels=[],
                    suggest_domain=base,
                )
            )
    return routes, TakedownContext(nature=asset.nature), missing


# --- Entrada ------------------------------------------------------------------------------


async def routes_for(
    db: AsyncSession, asset: Asset, scope: ClientScope = FULL
) -> TakedownRoutes:
    catalog = Catalog(await provider_service.list_providers(db, active_only=True))
    missing: list[str] = []
    if asset.type == AssetType.DOMAIN:
        routes, context, missing = _domain_routes(asset, catalog, asset.nature)
        routes = _domain_platform_routes(asset, catalog) + routes
    elif asset.type == AssetType.IP:
        routes, cdns = _hosting_routes(asset, catalog, asset.nature)
        context = TakedownContext(nature=asset.nature, behind_cdn=cdns)
        missing = ["hosting"] if asset.hosting is None else []
    else:
        routes, context, missing = await _dependent_routes(db, asset, catalog, scope)

    # Aviso «registro reciente» (solo informativo): días de la configuración general.
    if context.domain_age_days is not None:
        days = (
            (await settings_service.get(db)).recent_registration_days
            if db is not None
            else RECENT_DAYS
        )
        context.recently_registered = context.domain_age_days <= days
    routes += _blocklist_route(catalog, asset.type, getattr(asset, "reputation", None))
    for r in routes:
        # Proveedor descubierto que quizá ya está en el catálogo con otras reglas (p. ej. dado de
        # alta como hosting por su ASN y ahora descubierto como DNS por sus NS).
        if r.suggest_provider and not r.provider_id:
            existing = catalog.similar([r.provider, r.suggest_provider.name])
            if existing:
                r.suggest_existing_provider_id = existing.id
                r.suggest_existing_provider = existing.name
    routes.sort(key=lambda r: (r.priority, ROUTE_ORDER.index(r.kind)))
    routes = _merge_same_provider(routes)
    # Se proponen las vías con canal y, en dominios, siempre registrador, hosting y DNS. La
    # sugerencia de registrar el dominio de una URL no es una vía de reporte y se mantiene.
    proposed = [r for r in routes if _proposed(r, asset.type)]
    without = [r for r in routes if r not in proposed and r.provider]
    return TakedownRoutes(
        applicable=True,
        context=context,
        routes=proposed,
        without_channel=without,
        missing_tools=missing,
    )
