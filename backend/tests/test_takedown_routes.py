"""Motor de vías de takedown (takedown_service.routes_for): orden según la naturaleza, fusión por
proveedor, vías propuestas frente a «sin canal», propuestas de alta y activos dependientes.

No usa la BD: el catálogo y el dominio vinculado de una URL se sustituyen por datos en memoria."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.models.asset import Asset, AssetNature, AssetType
from app.models.provider import Provider
from app.services import takedown_service
from app.services.takedown_service import name_key, routes_for
from app.tools.domains import registrable_domain

# --- Datos de prueba -----------------------------------------------------------------------


def provider(name: str, kinds: list[str], rules: dict, channels: list[dict] | None = None, **kw):
    return Provider(
        id=uuid.uuid4(),
        name=name,
        kinds=kinds,
        asset_types=kw.pop("asset_types", []),
        match_rules=rules,
        channels=channels or [],
        notes=kw.pop("notes", None),
        active=True,
    )


def email(value: str, preferred: bool = False) -> dict:
    return {"kind": "email", "value": value, "label": "", "preferred": preferred}


def domain(value: str = "phish-banco.com", **fields) -> Asset:
    """Dominio con WHOIS, DNS y Hosting ya ejecutados (sobrescribibles)."""
    data = {
        "registrar": "Registrador Ejemplo SL",
        "registrar_iana_id": "9999",
        "registrar_abuse_email": "abuse@registrador.example",
        "dns_records": {"A": ["203.0.113.10"]},
        "hosting": [
            {
                "ip": "203.0.113.10",
                "asn": 64500,
                "org": "Hosting Ejemplo SL",
                "abuse_email": "abuse@hosting.example",
            }
        ],
    }
    return Asset(id=uuid.uuid4(), type=AssetType.DOMAIN, value=value, **{**data, **fields})


@pytest.fixture
def catalog(monkeypatch):
    """Sustituye el catálogo de la BD; el test añade proveedores a la lista devuelta."""
    providers: list[Provider] = []

    async def list_providers(_db, active_only=True):
        return providers

    monkeypatch.setattr(takedown_service.provider_service, "list_providers", list_providers)
    return providers


def kinds(routes) -> list[str]:
    return [r.kind for r in routes]


def by_kind(routes, kind: str):
    return next(r for r in routes if r.kind == kind)


# --- Utilidades ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("ejemplo.com", "ejemplo.com"),
        ("a.b.ejemplo.com.", "ejemplo.com"),
        ("www.ejemplo.co.uk", "ejemplo.co.uk"),
        ("tienda.ejemplo.com.br", "ejemplo.com.br"),
    ],
)
def test_registrable_domain(host, expected):
    assert registrable_domain(host) == expected


@pytest.mark.parametrize(
    "name", ["Raiola Networks S.L.", "RAIOLANETWORKS-MNT", "raiolanetworks.es", "ns1.raiolanetworks.es"]
)
def test_name_key_equivalentes(name):
    assert name_key(name) == "raiolanetworks"


# --- Orden según la naturaleza -------------------------------------------------------------


async def test_registro_malicioso_registrador_primero(catalog):
    result = await routes_for(None, domain(nature=AssetNature.MALICIOUS_REGISTRATION))
    assert kinds(result.routes)[:2] == ["registrar", "hosting"]


async def test_sitio_comprometido_hosting_primero_y_registrador_al_final(catalog):
    result = await routes_for(None, domain(nature=AssetNature.COMPROMISED))
    assert kinds(result.routes) == ["hosting", "registrar"]
    assert "sitio legítimo comprometido" in by_kind(result.routes, "hosting").reason


async def test_sin_naturaleza_registrador_primero_y_hosting_justo_detras(catalog):
    result = await routes_for(None, domain())
    assert kinds(result.routes) == ["registrar", "hosting"]
    assert "fíjala en la cabecera" in by_kind(result.routes, "registrar").reason


async def test_cdn_va_antes_que_el_hosting_que_oculta(catalog):
    hosting = [
        {"ip": "104.16.0.1", "asn": 13335, "cdn": "Cloudflare", "abuse_email": "abuse@cf.example"},
        {"ip": "203.0.113.10", "asn": 64500, "org": "Hosting Ejemplo SL", "abuse_email": "a@h.example"},
    ]
    result = await routes_for(None, domain(nature=AssetNature.COMPROMISED, hosting=hosting))
    assert kinds(result.routes)[:2] == ["cdn", "hosting"]
    assert result.context.behind_cdn == ["Cloudflare"]


async def test_registro_reciente_es_solo_informativo(catalog):
    reciente = datetime.now(UTC) - timedelta(days=10)
    result = await routes_for(None, domain(whois_created_at=reciente))
    assert result.context.recently_registered is True
    assert result.context.domain_age_days == 10
    assert kinds(result.routes) == ["registrar", "hosting"]  # El orden no cambia.


# --- Fusión por proveedor ------------------------------------------------------------------


async def test_mismo_proveedor_en_varias_vias_se_fusiona(catalog):
    cloudflare = provider(
        "Cloudflare",
        ["registrar", "cdn", "dns"],
        {"iana_ids": ["1910"], "asns": [13335], "ns_suffixes": ["ns.cloudflare.com"]},
        [email("abuse@cloudflare.example", preferred=True)],
    )
    catalog.append(cloudflare)
    asset = domain(
        registrar="Cloudflare, Inc.",
        registrar_iana_id="1910",
        registrar_abuse_email="registrar-abuse@cloudflare.example",
        dns_records={"NS": ["ada.ns.cloudflare.com.", "bob.ns.cloudflare.com."]},
        hosting=[{"ip": "104.16.0.1", "asn": 13335, "cdn": "Cloudflare"}],
    )
    result = await routes_for(None, asset)

    cf_routes = [r for r in result.routes if r.provider_id == cloudflare.id]
    assert len(cf_routes) == 1
    route = cf_routes[0]
    assert route.kind == "registrar"  # La más prioritaria sin naturaleza.
    assert set(route.also_kinds) == {"cdn", "dns"}
    assert set(route.found_by) == {"whois", "hosting", "dns"}
    values = [c.value for c in route.channels]
    assert values[0] == "abuse@cloudflare.example"  # El preferido del catálogo, primero.
    assert "registrar-abuse@cloudflare.example" in values
    assert len(values) == len({v.lower() for v in values})  # Sin canales repetidos.


# --- Propuestas frente a «sin canal» --------------------------------------------------------


async def test_en_dominios_registrador_hosting_y_dns_se_proponen_aunque_no_tengan_canal(catalog):
    asset = domain(
        registrar_abuse_email=None,
        registrar_iana_id=None,
        dns_records={"NS": ["ns1.dns-ejemplo.net."]},
        hosting=[{"ip": "203.0.113.10", "asn": 64500, "org": "Hosting Ejemplo SL"}],
    )
    result = await routes_for(None, asset)
    assert set(kinds(result.routes)) == {"registrar", "hosting", "dns"}
    assert all(not r.channels for r in result.routes if r.kind != "registrar")


async def test_correo_sin_canal_va_aparte_con_propuesta_de_alta(catalog):
    result = await routes_for(None, domain(dns_records={"MX": ["10 mx1.correo-ejemplo.net."]}))
    assert "mail" not in kinds(result.routes)
    mail = by_kind(result.without_channel, "mail")
    assert mail.suggest_provider.match_rules.mx_suffixes == ["correo-ejemplo.net"]


async def test_registro_del_tld_sin_catalogo_va_aparte_y_sus_enlaces_son_informativos(catalog):
    result = await routes_for(None, domain(registry_name="VeriSign", registry_url="https://verisign.example"))
    registry = by_kind(result.without_channel, "registry")
    assert registry.provider == "VeriSign"
    assert registry.channels and all(c.informational for c in registry.channels)
    assert registry.suggest_provider.match_rules.tlds == ["com"]


async def test_registro_del_tld_en_el_catalogo_se_propone(catalog):
    catalog.append(provider("Verisign", ["registry"], {"tlds": ["com"]}, [email("abuse@verisign.example")]))
    result = await routes_for(None, domain())
    assert by_kind(result.routes, "registry").provider == "Verisign"


async def test_dns_propio_del_dominio_no_es_una_via(catalog):
    result = await routes_for(None, domain(dns_records={"NS": ["ns1.phish-banco.com."]}))
    assert "dns" not in kinds(result.routes + result.without_channel)


# --- Proveedores descubiertos --------------------------------------------------------------


async def test_registrador_no_catalogado_se_propone_sin_la_queja_a_icann(catalog):
    result = await routes_for(None, domain())
    registrar = by_kind(result.routes, "registrar")
    assert any("icann" in c.value.lower() for c in registrar.channels)
    suggestion = registrar.suggest_provider
    assert suggestion.name == "Registrador Ejemplo SL"
    assert suggestion.match_rules.iana_ids == ["9999"]
    assert [c.value for c in suggestion.channels] == ["abuse@registrador.example"]


async def test_registrador_catalogado_por_nombre_sin_iana_id(catalog):
    registrador = provider("Registrador Ejemplo", ["registrar"], {}, [email("abuse@reg.example")])
    catalog.append(registrador)
    result = await routes_for(None, domain(registrar="REGISTRADOR EJEMPLO S.L."))
    route = by_kind(result.routes, "registrar")
    assert route.provider_id == registrador.id
    assert route.suggest_provider is None


async def test_proveedor_descubierto_equivalente_a_uno_del_catalogo(catalog):
    raiola = provider("Raiola Networks S.L.", ["hosting"], {"asns": [49453]}, [email("abuse@raiola.example")])
    catalog.append(raiola)
    result = await routes_for(None, domain(dns_records={"NS": ["ns1.raiolanetworks.es."]}))
    dns = by_kind(result.routes, "dns")
    assert dns.provider_id is None
    assert dns.suggest_existing_provider_id == raiola.id


async def test_hosting_no_catalogado_propone_alta_por_asn(catalog):
    result = await routes_for(None, domain())
    hosting = by_kind(result.routes, "hosting")
    assert hosting.provider == "Hosting Ejemplo SL"
    assert hosting.suggest_provider.match_rules.asns == [64500]


# --- Contexto ------------------------------------------------------------------------------


async def test_dominio_sin_herramientas_ejecutadas(catalog):
    asset = Asset(id=uuid.uuid4(), type=AssetType.DOMAIN, value="nuevo.com")
    result = await routes_for(None, asset)
    assert result.missing_tools == ["whois", "dns", "hosting"]
    assert result.context.resolves is None


async def test_dominio_que_no_resuelve(catalog):
    result = await routes_for(None, domain(dns_records={}, hosting=[]))
    assert result.context.resolves is False
    assert "no resuelve" in by_kind(result.routes, "registrar").reason


async def test_listas_de_bloqueo_al_final_y_complementarias(catalog):
    form = {"kind": "form", "value": "https://sb.example", "label": ""}
    catalog.append(provider("Safe Browsing", ["blocklist"], {}, [form]))
    result = await routes_for(None, domain())
    last = result.routes[-1]
    assert last.kind == "blocklist"
    assert last.complementary
    assert last.channels[0].label == "Safe Browsing"


# --- URLs ----------------------------------------------------------------------------------


@pytest.fixture
def linked_domain(monkeypatch):
    """Sustituye la búsqueda en BD del dominio de una URL; por defecto, no registrado."""
    found: dict[str, Asset] = {}

    async def _linked(_db, host, _scope):
        return next((a for v, a in found.items() if host == v or host.endswith(f".{v}")), None)

    monkeypatch.setattr(takedown_service, "_linked_domain", _linked)
    return found


async def test_url_de_un_dominio_no_registrado_sugiere_registrarlo(catalog, linked_domain):
    asset = Asset(id=uuid.uuid4(), type=AssetType.URL, value="https://login.phish-banco.com/a")
    result = await routes_for(None, asset)
    assert kinds(result.routes) == ["domain"]
    assert result.routes[0].suggest_domain == "phish-banco.com"


async def test_url_de_un_dominio_registrado_hereda_sus_vias(catalog, linked_domain):
    dominio = domain(nature=AssetNature.MALICIOUS_REGISTRATION)
    linked_domain[dominio.value] = dominio
    asset = Asset(id=uuid.uuid4(), type=AssetType.URL, value="https://login.phish-banco.com/a")
    result = await routes_for(None, asset)
    registrar = by_kind(result.routes, "registrar")
    assert registrar.via_asset_value == "phish-banco.com"
    assert registrar.priority == 2  # Un punto por detrás de la del propio dominio.


async def test_url_en_una_plataforma_del_catalogo(catalog, linked_domain):
    sites = provider(
        "Google Sites",
        ["platform"],
        {"host_suffixes": ["sites.google.com"]},
        [{"kind": "form", "value": "https://support.google.example/report", "label": ""}],
    )
    catalog.append(sites)
    asset = Asset(id=uuid.uuid4(), type=AssetType.URL, value="https://sites.google.com/view/phish")
    result = await routes_for(None, asset)
    assert kinds(result.routes) == ["platform"]
    assert result.routes[0].provider_id == sites.id


async def test_url_con_datos_propios_usa_sus_vias_de_dominio(catalog, linked_domain):
    # Aunque el dominio esté registrado como activo, mandan los datos de las herramientas de la URL.
    linked_domain["phish-banco.com"] = domain(registrar="Otro registrador")
    data = {k: v for k, v in vars(domain()).items() if not k.startswith("_") and k not in ("id", "type", "value")}
    asset = Asset(id=uuid.uuid4(), type=AssetType.URL, value="https://login.phish-banco.com/a", **data)
    result = await routes_for(None, asset)
    registrar = by_kind(result.routes, "registrar")
    assert registrar.provider == "Registrador Ejemplo SL"
    assert registrar.via_asset_id is None
    assert "hosting" in kinds(result.routes)
    assert result.missing_tools == []


async def test_url_sin_datos_indica_las_herramientas_que_faltan(catalog, linked_domain):
    asset = Asset(id=uuid.uuid4(), type=AssetType.URL, value="https://login.phish-banco.com/a")
    result = await routes_for(None, asset)
    assert result.missing_tools == ["whois", "dns", "hosting"]


async def test_url_con_ip_solo_necesita_hosting(catalog, linked_domain):
    asset = Asset(id=uuid.uuid4(), type=AssetType.URL, value="http://203.0.113.5/login")
    result = await routes_for(None, asset)
    assert result.missing_tools == ["hosting"]
