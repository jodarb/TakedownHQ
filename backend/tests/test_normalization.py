"""Normalización de activos (AssetCreate) e IOCs (normalize_ioc): refang, minúsculas, punycode y
validación por tipo."""

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.models.asset import AssetType
from app.models.ioc import IocType
from app.schemas.asset import AssetCreate, refang
from app.schemas.ioc import normalize_ioc


def asset_value(type_: AssetType, raw: str, **extra) -> str:
    return AssetCreate(type=type_, value=raw, **extra).value


# --- Refang --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("hxxps://ejemplo[.]com", "https://ejemplo.com"),
        ("HXXP://ejemplo(.)com", "http://ejemplo.com"),
        ("ejemplo[dot]com", "ejemplo.com"),
        ("usuario[@]ejemplo[.]com", "usuario@ejemplo.com"),
        ("https[://]ejemplo[.]com", "https://ejemplo.com"),
        ("ejemplo.com", "ejemplo.com"),
        # Variantes del esquema y su separador
        ("hxxps[:]//ejemplo[.]com/a", "https://ejemplo.com/a"),
        ("h**ps://ejemplo.com", "https://ejemplo.com"),
        ("h__ps://ejemplo.com", "https://ejemplo.com"),
        ("[https]://ejemplo[.]com", "https://ejemplo.com"),
        ("https:[//]ejemplo.com", "https://ejemplo.com"),
        ("hxxps : // ejemplo[.]com", "https://ejemplo.com"),
        ("fxp://ejemplo[.]com", "ftp://ejemplo.com"),
        # Variantes del punto, la barra y la arroba
        ("ejemplo{.}com", "ejemplo.com"),
        ("ejemplo[ . ]com", "ejemplo.com"),
        ("ejemplo(dot)com", "ejemplo.com"),
        ("ejemplo\\.com", "ejemplo.com"),
        ("ejemplo[.com", "ejemplo.com"),
        ("ejemplo.]com", "ejemplo.com"),
        ("https://ejemplo[.]com[/]login", "https://ejemplo.com/login"),
        ("usuario(at)ejemplo[.]com", "usuario@ejemplo.com"),
        ("1.2.3[.]4", "1.2.3.4"),
        # Caracteres invisibles pegados de un informe
        ("\u200bhxxps://ejemplo[.]com\ufeff", "https://ejemplo.com"),
        # Sin defang no cambia (corchetes legítimos en la ruta)
        ("https://ejemplo.com/a.js?c=[1]", "https://ejemplo.com/a.js?c=[1]"),
    ],
)
def test_refang(raw, expected):
    assert refang(raw) == expected


def test_url_defanged_se_da_de_alta_sin_defang():
    raw = "hxxps[:]//Login[.]Ejemplo[.]com[/]Cuenta"
    assert asset_value(AssetType.URL, raw) == "https://login.ejemplo.com/Cuenta"


def test_dominio_defanged_con_variantes():
    assert asset_value(AssetType.DOMAIN, "sub{.}ejemplo[dot]COM") == "sub.ejemplo.com"


# --- Dominios ------------------------------------------------------------------------------


def test_dominio_defanged_en_mayusculas_y_con_punto_final():
    assert asset_value(AssetType.DOMAIN, "  Ejemplo[.]COM.  ") == "ejemplo.com"


def test_dominio_internacionalizado_pasa_a_punycode():
    assert asset_value(AssetType.DOMAIN, "señor.es") == "xn--seor-hqa.es"


@pytest.mark.parametrize("raw", ["https://ejemplo.com", "ejemplo.com/ruta", "ejemplo", "a..com"])
def test_dominio_no_valido(raw):
    with pytest.raises(ValidationError):
        AssetCreate(type=AssetType.DOMAIN, value=raw)


# --- URLs ----------------------------------------------------------------------------------


def test_url_defanged_normaliza_esquema_y_host_pero_no_la_ruta():
    raw = "hxxps://Login.Ejemplo[.]com/Cuenta/Acceso?ID=Ab"
    assert asset_value(AssetType.URL, raw) == "https://login.ejemplo.com/Cuenta/Acceso?ID=Ab"


@pytest.mark.parametrize("raw", ["ejemplo.com/ruta", "javascript:alert(1)", "https://"])
def test_url_sin_esquema_valido_o_sin_host(raw):
    with pytest.raises(ValidationError):
        AssetCreate(type=AssetType.URL, value=raw)


# --- Reglas del alta -----------------------------------------------------------------------


def test_tipos_no_habilitados_se_rechazan_en_el_alta():
    with pytest.raises(ValidationError, match="no admitido"):
        AssetCreate(type=AssetType.IP, value="8.8.8.8")


def test_registrador_solo_en_dominios():
    with pytest.raises(ValidationError, match="registrador"):
        AssetCreate(type=AssetType.URL, value="https://ejemplo.com", registrar="Registrador SL")


def test_fecha_whois_en_el_futuro_se_rechaza():
    futuro = datetime.now(UTC) + timedelta(days=1)
    with pytest.raises(ValidationError, match="futuro"):
        AssetCreate(type=AssetType.DOMAIN, value="ejemplo.com", whois_created_at=futuro)


def test_fecha_sin_zona_horaria_se_rechaza():
    with pytest.raises(ValidationError, match="zona horaria"):
        AssetCreate(type=AssetType.DOMAIN, value="ejemplo.com", detected_at=datetime(2026, 1, 1))  # noqa: DTZ001


def test_campos_de_texto_vacios_quedan_a_none():
    asset = AssetCreate(type=AssetType.DOMAIN, value="ejemplo.com", notes="   ", registrar=" ")
    assert asset.notes is None
    assert asset.registrar is None


# --- IOCs ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("type_", "raw", "expected"),
    [
        (IocType.DOMAIN, "Kit-Phish[.]COM", "kit-phish.com"),
        (IocType.URL, "hxxp://Ejemplo[.]com/a", "http://ejemplo.com/a"),
        (IocType.IP, "1[.]2[.]3[.]4", "1.2.3.4"),
        (IocType.IP, "2001:DB8::0001", "2001:db8::1"),
        (IocType.EMAIL, "Phish[@]Ejemplo[.]COM", "Phish@ejemplo.com"),
        (IocType.PHONE, "+34 600 12-34-56", "+34600123456"),
        (IocType.HASH_SHA256, "AB" * 32, "ab" * 32),
        (IocType.TELEGRAM_BOT, "  123456:ABC-def  ", "123456:ABC-def"),
    ],
)
def test_normalize_ioc(type_, raw, expected):
    assert normalize_ioc(type_, raw) == expected


@pytest.mark.parametrize(
    ("type_", "raw"),
    [
        (IocType.IP, "999.1.1.1"),
        (IocType.HASH_SHA256, "abc123"),
        (IocType.EMAIL, "sin-arroba.com"),
        (IocType.PHONE, "123"),
        (IocType.OTHER, "   "),
    ],
)
def test_normalize_ioc_no_valido(type_, raw):
    with pytest.raises(ValueError):
        normalize_ioc(type_, raw)
