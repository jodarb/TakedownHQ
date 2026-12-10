"""Dominios de una URL o de un dominio para darlos de alta como activos (asset_service.domain_link)."""

from app.models.asset import Asset, AssetType
from app.models.client import Client
from app.services.asset_service import domain_link


async def add(db, type: AssetType, value: str, client: Client | None = None) -> Asset:
    asset = Asset(type=type, value=value, client_id=client.id if client else None)
    db.add(asset)
    await db.commit()
    return asset


def summary(link) -> list[tuple[str, bool, bool]]:
    return [(i.value, i.registrable, i.asset_id is not None) for i in link.items]


async def test_subdominio_propone_host_y_dominio_registrado(db):
    url = await add(db, AssetType.URL, "https://drive.google.com/file/d/abc123/view")
    link = await domain_link(db, url)
    assert link.host == "drive.google.com"
    assert summary(link) == [("drive.google.com", False, False), ("google.com", True, False)]


async def test_dominio_registrado_sin_subdominio_es_un_solo_candidato(db):
    url = await add(db, AssetType.URL, "https://pago.co.uk/tpv")
    assert summary(await domain_link(db, url)) == [("pago.co.uk", True, False)]


async def test_marca_los_ya_registrados_e_incluye_intermedios_registrados(db):
    url = await add(db, AssetType.URL, "https://a.b.ejemplo.com/x")
    mid = await add(db, AssetType.DOMAIN, "b.ejemplo.com")
    link = await domain_link(db, url)
    assert summary(link) == [
        ("a.b.ejemplo.com", False, False),
        ("b.ejemplo.com", False, True),
        ("ejemplo.com", True, False),
    ]
    assert link.items[1].asset_id == mid.id


async def test_prefiere_el_activo_del_mismo_cliente(db):
    acme = Client(name="Acme")
    otro = Client(name="Otro")
    db.add_all([acme, otro])
    await db.commit()
    url = await add(db, AssetType.URL, "https://ejemplo.com/x", acme)
    await add(db, AssetType.DOMAIN, "ejemplo.com", otro)
    propio = await add(db, AssetType.DOMAIN, "ejemplo.com", acme)
    assert (await domain_link(db, url)).items[0].asset_id == propio.id


async def test_url_con_ip_no_tiene_dominios(db):
    url = await add(db, AssetType.URL, "http://203.0.113.5/login")
    link = await domain_link(db, url)
    assert link.host == "203.0.113.5"
    assert link.items == []


async def test_subdominio_de_tipo_dominio_es_el_mismo_y_su_dominio_registrado(db):
    sub = await add(db, AssetType.DOMAIN, "login.banco-falso.com")
    link = await domain_link(db, sub)
    assert summary(link) == [
        ("login.banco-falso.com", False, True),
        ("banco-falso.com", True, False),
    ]
    assert link.items[0].asset_id == sub.id


async def test_dominio_registrado_de_tipo_dominio_es_un_solo_nivel(db):
    base = await add(db, AssetType.DOMAIN, "banco-falso.com")
    assert summary(await domain_link(db, base)) == [("banco-falso.com", True, True)]
