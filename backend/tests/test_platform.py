"""Detección de plataforma (tools/platforms.py) y la propuesta de alta de plataformas conocidas en el
motor de vías."""

import uuid

import pytest

from app.models.asset import Asset, AssetStatus, AssetType
from app.services import takedown_service
from app.services.takedown_service import routes_for
from app.tools import TOOLS, AssetSnapshot
from app.tools.platforms import KNOWN_PLATFORMS, detect

TOOL = TOOLS["platform"]


def url(
    value: str, platform: str | None = None, type: AssetType = AssetType.URL
) -> AssetSnapshot:
    return AssetSnapshot(
        id=uuid.uuid4(),
        type=type,
        value=value,
        status=AssetStatus.DETECTED,
        whois_created_at=None,
        registrar=None,
        subdomain_count=None,
        subdomains=None,
        dns_records=None,
        platform=platform,
    )


def run(value: str, platform: str | None = None, catalog: list | None = None):
    return TOOL.run(url(value, platform), {}, {"platform_catalog": catalog or []})


def test_urls_y_dominios_sin_red_y_al_registrar():
    assert TOOL.asset_types == {AssetType.URL, AssetType.DOMAIN}
    assert TOOL.writes == ("platform",)
    assert TOOL.needs_platform_catalog
    assert not TOOL.supports_vps
    assert TOOL.default_config.trigger_on_create


def test_lista_integrada_sin_duplicados():
    suffixes = [s for s, _ in KNOWN_PLATFORMS]
    assert len(suffixes) == len(set(suffixes))
    assert all(s == s.lower().strip(".") for s in suffixes)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("https://drive.google.com/file/d/abc/view", "Google Drive"),
        ("https://Phish-Banco.Web.App/login", "Firebase"),
        ("https://usuario.github.io/banco/", "GitHub Pages"),
        ("https://t.me/soporte_banco", "Telegram"),
        ("https://abc.blob.core.windows.net/x/index.html", "Azure Blob Storage"),
    ],
)
def test_rellena_la_plataforma_con_la_lista_integrada(value, expected):
    result = run(value)
    assert result.changes == {"platform": expected}
    assert result.output["platform_source"] == "Lista integrada"


def test_el_catalogo_manda_sobre_la_lista_integrada():
    catalog = [{"name": "Google", "host_suffixes": ["google.com"]}]
    result = run("https://drive.google.com/file/d/abc/view", catalog=catalog)
    assert result.changes == {"platform": "Google"}
    assert result.output["platform_source"] == "Catálogo de proveedores"
    assert result.output["matched_suffix"] == "google.com"


def test_dentro_de_cada_fuente_gana_el_sufijo_mas_largo():
    catalog = [
        {"name": "Google", "host_suffixes": ["google.com"]},
        {"name": "Google Sites", "host_suffixes": ["sites.google.com"]},
    ]
    assert detect("sites.google.com", catalog).name == "Google Sites"
    assert detect("drive.google.com", []).name == "Google Drive"
    assert detect("gist.github.com", []).name == "GitHub"


def test_no_confunde_dominios_que_solo_acaban_igual():
    assert detect("notgithub.io", []) is None
    assert detect("phish-x.com", []) is None
    assert detect("evil-t.me.example", []) is None


def test_reglas_del_catalogo_con_comodin_o_mayusculas():
    catalog = [{"name": "Hosting Gratis", "host_suffixes": ["*.Gratis-Web.example."]}]
    assert detect("banco.gratis-web.example", catalog).name == "Hosting Gratis"


def test_nunca_pisa_la_plataforma_del_activo():
    result = run("https://drive.google.com/file/d/abc", platform="Otra")
    assert result.changes == {}
    assert "Otra" in result.output["note"]
    # Si coincide (sin distinguir mayúsculas), no hay aviso.
    result = run("https://drive.google.com/file/d/abc", platform="google drive")
    assert result.changes == {}
    assert "note" not in result.output


def test_host_desconocido_o_ip():
    assert run("https://phish-banco.com/login").changes == {}
    result = run("http://203.0.113.5/login")
    assert result.changes == {}
    assert "IP" in result.output["note"]


# --- Motor de vías -------------------------------------------------------------------------


@pytest.fixture
def no_db(monkeypatch):
    async def list_providers(_db, active_only=True):
        return []

    async def linked(_db, _host, _scope):
        return None

    monkeypatch.setattr(takedown_service.provider_service, "list_providers", list_providers)
    monkeypatch.setattr(takedown_service, "_linked_domain", linked)


async def test_alta_de_una_plataforma_conocida_con_su_propio_dominio(no_db):
    asset = Asset(
        id=uuid.uuid4(),
        type=AssetType.URL,
        value="https://drive.google.com/file/d/abc/view",
        platform="Google Drive",
    )
    result = await routes_for(None, asset)
    route = next(r for r in result.routes + result.without_channel if r.kind == "platform")
    assert route.suggest_provider.match_rules.host_suffixes == ["drive.google.com"]


async def test_alta_de_una_plataforma_desconocida_con_el_dominio_registrado(no_db):
    asset = Asset(
        id=uuid.uuid4(),
        type=AssetType.URL,
        value="https://cdn.hosting-raro.example/a",
        platform="Hosting Raro",
    )
    result = await routes_for(None, asset)
    route = next(r for r in result.routes + result.without_channel if r.kind == "platform")
    assert route.suggest_provider.match_rules.host_suffixes == ["hosting-raro.example"]


async def test_url_en_plataforma_conocida_no_propone_registrar_su_dominio(no_db):
    # Aunque la detección aún no haya rellenado «Plataforma», el host basta.
    asset = Asset(id=uuid.uuid4(), type=AssetType.URL, value="https://drive.google.com/file/d/x")
    result = await routes_for(None, asset)
    all_routes = result.routes + result.without_channel
    assert [r.kind for r in all_routes] == ["platform"]
    assert all_routes[0].provider == "Google Drive"
    assert not any(r.suggest_domain for r in all_routes)


def test_dominio_alojado_en_una_plataforma():
    snap = url("banco-demo.netlify.app", type=AssetType.DOMAIN)
    result = TOOL.run(snap, {}, {"platform_catalog": []})
    assert result.changes == {"platform": "Netlify"}
    other = url("banco-falso.com", type=AssetType.DOMAIN)
    assert TOOL.run(other, {}, {"platform_catalog": []}).changes == {}


async def test_dominio_en_plataforma_conocida_lleva_su_via_primero(no_db):
    asset = Asset(
        id=uuid.uuid4(),
        type=AssetType.DOMAIN,
        value="banco-demo.netlify.app",
        registrar="Name.com, Inc.",
    )
    result = await routes_for(None, asset)
    first = result.routes[0]
    assert first.kind == "platform"
    assert first.provider == "Netlify"
    assert first.suggest_provider.match_rules.host_suffixes == ["netlify.app"]
    # El resto de vías del dominio se mantienen detrás.
    assert any(r.kind == "registrar" for r in result.routes + result.without_channel)


async def test_dominio_propio_no_lleva_via_de_plataforma(no_db):
    asset = Asset(id=uuid.uuid4(), type=AssetType.DOMAIN, value="banco-falso.com")
    result = await routes_for(None, asset)
    assert not any(r.kind == "platform" for r in result.routes + result.without_channel)
