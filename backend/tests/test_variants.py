"""Dominios parecidos: generación de variantes, dominios oficiales, comprobación en el worker (con
el DNS simulado) y API."""

from contextlib import asynccontextmanager
from datetime import UTC, datetime

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import security
from app.core.database import get_db
from app.main import app
from app.models.asset import Asset, AssetType
from app.models.client import Client
from app.models.user import User, UserRole
from app.models.watched_variant import VariantScan, WatchedVariant
from app.services import variant_service
from app.tools import typosquat
from app.workers import variant_runner

PASSWORD = "contraseña-de-prueba"


def test_variantes_validas_y_sin_el_original():
    variants = typosquat.generate("www.bancoejemplo.es")
    domains = [v.domain for v in variants]
    assert "bancoejemplo.es" not in domains
    assert len(domains) == len(set(domains))
    for expected, fuzzer in (
        ("bancoejemplo.com", "tld_swap"),
        ("bancoejempl.es", "omission"),
        ("bancoejenplo.es", "replacement"),
        ("banco-ejemplo.es", "hyphenation"),
        ("bancoejemplo-online.es", "dictionary"),
        ("bancoejemp1o.es", "homoglyph"),
    ):
        match = next(v for v in variants if v.domain == expected)
        assert match.fuzzer == fuzzer
    idn = [v for v in variants if v.fuzzer == "idn"]
    assert idn and all(v.domain.startswith("xn--") and v.unicode for v in idn)
    for v in variants:
        for label in v.domain.split("."):
            assert typosquat._valid_label(label), v.domain


def test_limite_y_segundo_nivel():
    assert len(typosquat.generate("bancoejemplo.es", limit=50)) == 50
    # El sufijo de dos niveles se conserva y el nombre es la marca.
    assert typosquat.split_domain("login.marca.com.co") == ("marca", "com.co")
    assert any(v.domain == "marca.com" for v in typosquat.generate("marca.com.co"))


def test_dominios_oficiales():
    assert variant_service.clean_official_domains(
        ["www.Marca.es", "marca[.]es", "*.otra.com", "", "login.otra.com"]
    ) == ["marca.es", "otra.com"]
    with pytest.raises(variant_service.OfficialDomainError):
        variant_service.clean_official_domains(["no es un dominio"])


def test_describe_change():
    old = WatchedVariant(
        registered=True, resolves=True, has_mx=False, ips=["1.1.1.1"], ns=["a.ns"], mx=[]
    )
    new = {
        "registered": True,
        "resolves": True,
        "has_mx": True,
        "ips": ["2.2.2.2"],
        "ns": ["a.ns"],
        "mx": ["mx.a"],
    }
    assert variant_service.describe_change(old, new) == "Otras IPs · Con correo (MX)"
    same = {**new, "ips": ["1.1.1.1"], "has_mx": False}
    assert variant_service.describe_change(old, same) is None


def _fake_dns(registered: dict[str, list[str]]):
    def check(domains):
        return {
            d: {
                "registered": d in registered,
                "resolves": bool(registered.get(d)),
                "has_mx": False,
                "ips": registered.get(d, []),
                "ns": ["ns.test"] if d in registered else [],
                "mx": [],
            }
            for d in domains
        }

    return check


async def _run_scan(db: AsyncSession, client: Client, monkeypatch, registered):
    monkeypatch.setattr(variant_service.celery_app, "send_task", lambda *a, **k: None)
    monkeypatch.setattr(variant_runner, "_check_all", _fake_dns(registered))
    monkeypatch.setattr(variant_runner, "_rdap_all", lambda ds: {d: {"registrar": "R"} for d in ds})
    scan = await variant_service.start_scan(db, client, None)

    @asynccontextmanager
    async def sessions():
        yield async_sessionmaker(db.bind, expire_on_commit=False)

    monkeypatch.setattr(variant_runner, "_sessions", sessions)
    scan_id = scan.id
    await variant_runner.execute(scan_id)
    db.expire_all()
    return await db.get(VariantScan, scan_id)


async def test_comprobacion_y_cambios(db, monkeypatch):
    client = Client(name="Marca", official_domains=["marca.es"])
    db.add(client)
    await db.commit()
    client_id = client.id

    scan = await _run_scan(db, client, monkeypatch, {"marca.com": ["1.2.3.4"]})
    assert scan.status == "success"
    assert scan.summary["registered"] == 1
    # La primera comprobación no cuenta lo registrado como nuevo.
    assert scan.summary["new_registered"] == 0
    row = await db.scalar(select(WatchedVariant).where(WatchedVariant.variant == "marca.com"))
    assert row.registered and row.resolves and row.registrar == "R"
    # La primera comprobación no marca cambios: es lo que había.
    assert row.change_summary is None
    total = await db.scalar(
        select(WatchedVariant.id).where(WatchedVariant.client_id == client_id).limit(1)
    )
    assert total is not None

    client = await db.get(Client, client_id)
    scan = await _run_scan(
        db, client, monkeypatch, {"marca.com": ["5.6.7.8"], "marca.net": ["9.9.9.9"]}
    )
    assert scan.summary["new_registered"] == 1
    assert scan.summary["changed"] == 2
    rows = {
        r.variant: r
        for r in (
            await db.scalars(select(WatchedVariant).where(WatchedVariant.registered.is_(True)))
        ).all()
    }
    assert rows["marca.com"].change_summary == "Otras IPs"
    assert rows["marca.net"].change_summary == "Registrada · Empieza a resolver"


async def test_quita_variantes_de_dominios_que_ya_no_son_oficiales(db, monkeypatch):
    client = Client(name="Marca2", official_domains=["marca.es"])
    db.add(client)
    await db.commit()
    client_id = client.id
    await _run_scan(db, client, monkeypatch, {})
    client = await db.get(Client, client_id)
    client.official_domains = ["otra.es"]
    await db.commit()
    await _run_scan(db, client, monkeypatch, {})
    bases = set((await db.scalars(select(WatchedVariant.base_domain).distinct())).all())
    assert bases == {"otra.es"}


async def _user(db, role: UserRole) -> User:
    user = User(
        username=f"{role.value}-v",
        role=role.value,
        password_hash=security.hash_password(PASSWORD),
        must_change_password=False,
    )
    db.add(user)
    await db.commit()
    return user


@asynccontextmanager
async def api(db, user: User):
    async def override():
        yield db

    app.dependency_overrides[get_db] = override
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="https://test") as c:
            res = await c.post(
                "/api/v1/auth/login", json={"username": user.username, "password": PASSWORD}
            )
            assert res.status_code == 200, res.text
            yield c
    finally:
        app.dependency_overrides.pop(get_db, None)


async def test_api(db, monkeypatch):
    monkeypatch.setattr(variant_service.celery_app, "send_task", lambda *a, **k: None)
    client = Client(name="Marca API")
    db.add(client)
    await db.commit()
    analyst = await _user(db, UserRole.ANALYST)
    admin = await _user(db, UserRole.ADMIN)
    base = f"/api/v1/clients/{client.id}"

    async with api(db, analyst) as c:
        # Sin dominios oficiales no hay nada que comprobar.
        assert (await c.post(f"{base}/variants/scan")).status_code == 409
        # Los dominios oficiales los cambia quien gestiona clientes.
        res = await c.put(f"{base}/official-domains", json={"domains": ["marca.es"]})
        assert res.status_code == 403

    async with api(db, admin) as c:
        res = await c.put(f"{base}/official-domains", json={"domains": ["www.marca.es"]})
        assert res.status_code == 200
        assert res.json()["official_domains"] == ["marca.es"]
        bad = await c.put(f"{base}/official-domains", json={"domains": ["no vale"]})
        assert bad.status_code == 422

    async with api(db, analyst) as c:
        res = await c.post(f"{base}/variants/scan")
        assert res.status_code == 202
        assert res.json()["status"] == "pending"
        # Una sola en marcha por cliente.
        assert (await c.post(f"{base}/variants/scan")).status_code == 409

    db.add(
        WatchedVariant(
            client_id=client.id,
            base_domain="marca.es",
            variant="marca.com",
            fuzzer="tld_swap",
            registered=True,
            resolves=True,
            has_mx=False,
            ips=["1.2.3.4"],
            ns=[],
            mx=[],
            last_checked_at=datetime.now(UTC),
        )
    )
    db.add(Asset(type=AssetType.DOMAIN, value="marca.com", client_id=client.id))
    await db.commit()
    async with api(db, analyst) as c:
        page = (await c.get(f"{base}/variants", params={"registered": "true"})).json()
    assert page["total"] == 1
    assert page["counts"]["registered"] == 1
    assert page["items"][0]["asset_id"] is not None
    assert page["scan"]["status"] == "pending"
