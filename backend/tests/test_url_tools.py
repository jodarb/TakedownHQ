"""Herramientas de dominio sobre URLs: host y dominio objetivo, Subdominios (dominios legítimos y
límite), «solo a mano» por tipo de activo y la lista de dominios legítimos (alta y filtrado de los
dominios hermanos del certificado TLS)."""

import uuid

import pytest

from app.models.asset import AssetStatus, AssetType
from app.schemas.legit_domain import LegitDomainCreate
from app.services import legit_domain_service
from app.services.exceptions import ConflictError
from app.tools import TOOLS, AssetSnapshot, subdomains
from app.tools.domains import in_domains, target_host


def snapshot(type: AssetType, value: str) -> AssetSnapshot:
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
    )


@pytest.mark.parametrize(
    ("type", "value", "expected"),
    [
        (AssetType.DOMAIN, "ejemplo.com", "ejemplo.com"),
        (AssetType.URL, "https://Drive.Google.com/file/d/abc/view", "drive.google.com"),
        (AssetType.URL, "https://ñandú.es/x", "xn--and-6ma2c.es"),
        (AssetType.URL, "http://203.0.113.5:8080/login", "203.0.113.5"),
        (AssetType.EMAIL, "a@ejemplo.com", None),
    ],
)
def test_target_host(type, value, expected):
    assert target_host(type, value) == expected


def test_in_domains_cubre_el_dominio_y_sus_subdominios():
    assert in_domains("mail.google.com", ["google.com"]) == "google.com"
    assert in_domains("google.com", ["google.com"]) == "google.com"
    assert in_domains("notgoogle.com", ["google.com"]) is None


# --- Subdominios ---------------------------------------------------------------------------


@pytest.fixture
def crtsh(monkeypatch):
    """Sustituye crt.sh: devuelve 30 subdominios del dominio consultado y anota cuál fue."""
    queried: list[str] = []

    def fake(_client, domain):
        queried.append(domain)
        return {f"h{i:02}.{domain}" for i in range(30)}, 30

    monkeypatch.setattr(subdomains, "_from_crtsh", fake)
    return queried


def run_subdomains(asset: AssetSnapshot, legit: list[str] | None = None, **settings):
    tool = TOOLS["subdomains"]
    params = {"legit_domains": ["google.com"] if legit is None else legit}
    return tool.run(asset, tool.resolve_settings(settings), params)


def test_en_urls_consulta_el_dominio_registrado(crtsh):
    result = run_subdomains(snapshot(AssetType.URL, "https://login.phish-banco.com/a"))
    assert crtsh == ["phish-banco.com"]
    assert result.changes["subdomain_count"] == 30


def test_dominios_legitimos_no_se_consultan(crtsh):
    result = run_subdomains(snapshot(AssetType.URL, "https://drive.google.com/file/d/abc/view"))
    assert crtsh == []
    assert result.changes == {}
    assert "google.com" in result.output["skipped"]


def test_la_lista_cubre_los_subdominios_de_un_activo_dominio(crtsh):
    result = run_subdomains(snapshot(AssetType.DOMAIN, "tienda.ejemplo.com"), ["ejemplo.com"])
    assert crtsh == []
    assert result.changes == {}


def test_limite_de_subdominios_guardados(crtsh):
    result = run_subdomains(snapshot(AssetType.DOMAIN, "ejemplo.com"), max_subdomains=10)
    assert result.changes["subdomain_count"] == 30
    assert len(result.changes["subdomains"]) == 10
    assert "10 de 30" in result.output["truncated"]


def test_url_con_ip_no_tiene_subdominios(crtsh):
    result = run_subdomains(snapshot(AssetType.URL, "http://203.0.113.5/login"))
    assert crtsh == []
    assert result.changes == {}


# --- Dominios legítimos --------------------------------------------------------------------


def test_alta_normaliza_el_dominio():
    assert LegitDomainCreate(domain=" *.Google[.]com ").domain == "google.com"
    assert LegitDomainCreate(domain="ñandú.es").domain == "xn--and-6ma2c.es"
    with pytest.raises(ValueError):
        LegitDomainCreate(domain="https://ejemplo.com/x")


async def test_alta_y_baja_en_la_lista(db):
    await legit_domain_service.add(db, LegitDomainCreate(domain="ejemplo.com", note="Web oficial"))
    with pytest.raises(ConflictError):
        await legit_domain_service.add(db, LegitDomainCreate(domain="EJEMPLO.com"))
    assert await legit_domain_service.domains(db) == ["ejemplo.com"]
    assert await legit_domain_service.remove(db, "ejemplo.com")
    assert not await legit_domain_service.remove(db, "ejemplo.com")


TLS = {"issuer_cn": "R3", "foreign_sans": ["phish-otro.com", "android.com", "goo.gl"]}


def test_tls_separa_los_hermanos_legitimos():
    tls = legit_domain_service.filter_tls(TLS, "phish-banco.com", ["android.com"])
    assert tls["foreign_sans"] == ["phish-otro.com", "goo.gl"]
    assert tls["legit_sans"] == ["android.com"]
    assert tls["legit_host"] is None
    assert tls["issuer_cn"] == "R3"


def test_tls_de_un_host_legitimo_oculta_todos_sus_hermanos():
    tls = legit_domain_service.filter_tls(TLS, "drive.google.com", ["google.com"])
    assert tls["foreign_sans"] == []
    assert tls["legit_sans"] == TLS["foreign_sans"]
    assert tls["legit_host"] == "google.com"


def test_tls_sin_hermanos_no_cambia():
    assert legit_domain_service.filter_tls(None, "a.com", ["a.com"]) is None
    tls = {"foreign_sans": []}
    assert legit_domain_service.filter_tls(tls, "a.com", ["a.com"]) is tls


# --- Configuración -------------------------------------------------------------------------


def test_subdominios_solo_a_mano_en_urls():
    tool = TOOLS["subdomains"]
    assert tool.manual_only_for(AssetType.URL)
    assert not tool.manual_only_for(AssetType.DOMAIN)
