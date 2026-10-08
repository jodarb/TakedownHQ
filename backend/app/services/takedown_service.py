"""Vías de takedown sugeridas para un activo. Se calculan al consultarlas (no se guardan) a partir
de sus propiedades (las que rellenan WHOIS, DNS y Hosting), su naturaleza y el catálogo de
proveedores. Son recomendaciones: se devuelven todas, ordenadas por prioridad.

Naturaleza (la fija el analista; si no, en dominios se deduce de la antigüedad WHOIS):
- Registro malicioso (o dominio ≤ RECENT_DAYS): primero el registrador, que suspende el dominio.
- Sitio comprometido (o dominio antiguo): primero CDN/hosting; el registrador, al final.
- Abuso de un servicio: primero el servicio o plataforma que aloja el contenido.
En todos los casos, un CDN va antes que el hosting que oculta, y las vías de bloqueo se proponen
siempre en paralelo.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.asset import Asset, AssetNature, AssetType
from app.models.provider import Provider, ProviderKind
from app.schemas.takedown import TakedownChannel, TakedownContext, TakedownRoute, TakedownRoutes
from app.services import provider_service
from app.tools.providers import ICANN_COMPLAINT, Channel, iana_tld_page

RECENT_DAYS = 90
# Segundos niveles habituales bajo ccTLD (ejemplo.co.uk, ejemplo.com.br…).
_COMMON_SLDS = {"co", "com", "net", "org", "gov", "gob", "edu", "ac", "nom"}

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


def registrable_domain(host: str) -> str:
    """Aproximación al dominio registrado de un host, sin lista de sufijos públicos."""
    labels = host.lower().rstrip(".").split(".")
    if len(labels) >= 3 and len(labels[-1]) == 2 and labels[-2] in _COMMON_SLDS:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def _host_of(value: str) -> str | None:
    if "://" in value:
        return urlsplit(value).hostname
    if "@" in value:
        return value.rsplit("@", 1)[1].lower()
    return None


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

    def blocklists(self, asset_type: AssetType) -> list[Provider]:
        return [
            p
            for p in self.providers
            if ProviderKind.BLOCKLIST.value in p.kinds
            and (not p.asset_types or asset_type.value in p.asset_types)
        ]


def _channels(provider: Provider | None, *extra: TakedownChannel) -> list[TakedownChannel]:
    """Canales del catálogo (preferidos primero) seguidos de los obtenidos por RDAP, sin repetir."""
    result: list[TakedownChannel] = []
    seen: set[str] = set()
    catalog = sorted((provider.channels if provider else []), key=lambda c: not c.get("preferred"))
    for c in catalog:
        result.append(
            TakedownChannel(
                kind=c["kind"],
                value=c["value"],
                label=c.get("label") or f"Canal de {provider.name}",  # type: ignore[union-attr]
                preferred=bool(c.get("preferred")),
            )
        )
    for c in extra:
        result.append(c)
    unique = []
    for c in result:
        if c.value.lower() not in seen:
            seen.add(c.value.lower())
            unique.append(c)
    return unique


def _route(kind: str, priority: int, provider: Provider | None, **kwargs: Any) -> TakedownRoute:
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


def _blocklist_route(catalog: Catalog, asset_type: AssetType) -> list[TakedownRoute]:
    lists = catalog.blocklists(asset_type)
    if not lists:
        return []
    channels: list[TakedownChannel] = []
    for p in lists:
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
    cdn_rank = 1 if hosting_first or nature is None and asset.type == AssetType.IP else 2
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
                )
            )
    return routes, cdns


def _domain_routes(
    asset: Asset, catalog: Catalog, nature: AssetNature | None
) -> tuple[list[TakedownRoute], TakedownContext, list[str]]:
    domain = asset.value
    tld = domain.rsplit(".", 1)[-1]
    missing = [
        key
        for key, value in (
            ("whois", asset.registrar),
            ("dns", asset.dns_records),
            ("hosting", asset.hosting),
        )
        if value is None
    ]
    age_days = (datetime.now(UTC) - asset.whois_created_at).days if asset.whois_created_at else None
    recent = age_days <= RECENT_DAYS if age_days is not None else None
    inferred = nature is None and recent is not None
    if inferred:
        nature = AssetNature.MALICIOUS_REGISTRATION if recent else AssetNature.COMPROMISED
    resolves = None if asset.dns_records is None else bool(asset.dns_records)

    routes, cdns = _hosting_routes(asset, catalog, nature)

    # Registrador
    registrar = catalog.by_iana(asset.registrar_iana_id)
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
            "Suspende el dominio entero. Sin fecha de creación WHOIS ni naturaleza fijada no se "
            "puede valorar si es un registro malicioso o un sitio comprometido."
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
        )
    )

    # DNS y correo de terceros (secundarias)
    records = asset.dns_records or {}
    own = registrable_domain(domain)
    for kind, rtype, finder, reason in (
        (
            "dns",
            "NS",
            catalog.by_ns,
            "Sirve la zona DNS del dominio: puede retirarla si el registrador o el hosting no actúan.",
        ),
        (
            "mail",
            "MX",
            catalog.by_mx,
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
                )
            )

    # Registro del TLD (escalado)
    registry = catalog.by_tld(tld)
    routes.append(
        _route(
            "registry",
            6,
            registry,
            name=f"Registro de .{tld}",
            reason=(
                "Escalado si el registrador no responde. En muchos ccTLD el propio registro "
                "atiende el abuso directamente."
            ),
            channels=_channels(registry, _fixed(iana_tld_page(tld))),
        )
    )

    context = TakedownContext(
        nature=nature,
        nature_inferred=inferred,
        domain_age_days=age_days,
        recently_registered=recent,
        resolves=resolves,
        behind_cdn=cdns,
    )
    return routes, context, missing


# --- Activos que dependen de un dominio o de una plataforma -------------------------------

PLATFORM_REASONS = {
    AssetType.URL: "La URL está en un servicio de {name}: puede retirar ese contenido concreto.",
    AssetType.SOCIAL_PROFILE: "{name} puede suspender el perfil por suplantación o fraude.",
    AssetType.SOCIAL_POST: "{name} puede retirar la publicación o el anuncio.",
    AssetType.MOBILE_APP: "{name} puede retirar la app de su tienda.",
    AssetType.MARKETPLACE_LISTING: "{name} puede retirar el anuncio y bloquear al vendedor.",
    AssetType.PHONE: "{name} puede bloquear la cuenta asociada al número.",
    AssetType.EMAIL: "{name} gestiona el buzón: puede cerrarlo.",
    AssetType.OTHER: "{name} puede retirar el contenido.",
}


async def _linked_domain(db: AsyncSession, host: str) -> Asset | None:
    """Activo de tipo dominio registrado para el host o alguno de sus padres (el más específico)."""
    labels = host.lower().rstrip(".").split(".")
    candidates = [".".join(labels[i:]) for i in range(len(labels) - 1)]
    result = await db.execute(
        select(Asset).where(Asset.type == AssetType.DOMAIN, Asset.value.in_(candidates))
    )
    found = {a.value: a for a in result.scalars().all()}
    return next((found[c] for c in candidates if c in found), None)


async def _dependent_routes(
    db: AsyncSession, asset: Asset, catalog: Catalog
) -> tuple[list[TakedownRoute], TakedownContext]:
    host = _host_of(asset.value)
    platform = catalog.by_platform(asset.platform) or catalog.by_host(host)
    routes: list[TakedownRoute] = []
    if platform or asset.type != AssetType.URL:
        name = platform.name if platform else asset.platform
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
                    "platform", 1, platform, name=name, reason=reason, channels=_channels(platform)
                )
            )

    # URLs y correos: vías del dominio (si es un activo registrado) o sugerencia de registrarlo.
    if host and asset.type in (AssetType.URL, AssetType.EMAIL) and not platform:
        domain_asset = await _linked_domain(db, host)
        if domain_asset:
            nature = asset.nature or domain_asset.nature
            domain_routes, _, _ = _domain_routes(domain_asset, catalog, nature)
            for r in domain_routes:
                r.priority += 1
                r.via_asset_id = domain_asset.id
                r.via_asset_value = domain_asset.value
            routes += domain_routes
        else:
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
    return routes, TakedownContext(nature=asset.nature)


# --- Entrada ------------------------------------------------------------------------------


async def routes_for(db: AsyncSession, asset: Asset) -> TakedownRoutes:
    catalog = Catalog(await provider_service.list_providers(db, active_only=True))
    missing: list[str] = []
    if asset.type == AssetType.DOMAIN:
        routes, context, missing = _domain_routes(asset, catalog, asset.nature)
    elif asset.type == AssetType.IP:
        routes, cdns = _hosting_routes(asset, catalog, asset.nature)
        context = TakedownContext(nature=asset.nature, behind_cdn=cdns)
        missing = ["hosting"] if asset.hosting is None else []
    else:
        routes, context = await _dependent_routes(db, asset, catalog)

    routes += _blocklist_route(catalog, asset.type)
    routes.sort(key=lambda r: (r.priority, ROUTE_ORDER.index(r.kind)))
    return TakedownRoutes(applicable=True, context=context, routes=routes, missing_tools=missing)
