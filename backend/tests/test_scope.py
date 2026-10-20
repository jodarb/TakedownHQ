"""Visibilidad por cliente (fase B): un usuario restringido solo ve sus clientes (y los activos sin
cliente si se le marca); lo demás responde 404 o no sale en los listados."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core import security
from app.core.database import get_db
from app.main import app
from app.models.asset import Asset, AssetType
from app.models.client import Client
from app.models.evidence import Evidence
from app.models.ioc import Ioc, IocSighting
from app.models.user import User, UserClient, UserRole
from app.services import tool_service

PASSWORD = "contraseña-de-prueba"


@pytest.fixture(autouse=True)
def no_queue(monkeypatch):
    monkeypatch.setattr(tool_service.celery_app, "send_task", lambda *a, **kw: None)


@pytest.fixture
async def api(db) -> AsyncIterator[None]:
    async def override() -> AsyncIterator:
        yield db

    app.dependency_overrides[get_db] = override
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_db, None)


@asynccontextmanager
async def login(username: str) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="https://test") as c:
        res = await c.post("/api/v1/auth/login", json={"username": username, "password": PASSWORD})
        assert res.status_code == 200, res.text
        yield c


@pytest.fixture
async def world(db):
    """Dos clientes (A, visible; B, no) y un activo sin cliente, con un IOC visto en los tres."""
    a, b = Client(name="A"), Client(name="B")
    db.add_all([a, b])
    await db.flush()
    in_a = Asset(type=AssetType.DOMAIN, value="a.example", client_id=a.id)
    in_b = Asset(type=AssetType.DOMAIN, value="b.example", client_id=b.id)
    loose = Asset(type=AssetType.URL, value="https://a.example/login")
    db.add_all([in_a, in_b, loose])
    await db.flush()
    ioc = Ioc(type="ip", value="203.0.113.7")
    only_b = Ioc(type="ip", value="203.0.113.8")
    db.add_all([ioc, only_b])
    await db.flush()
    for asset in (in_a, in_b, loose):
        db.add(IocSighting(ioc_id=ioc.id, asset_id=asset.id, source="manual"))
    db.add(IocSighting(ioc_id=only_b.id, asset_id=in_b.id, source="manual"))
    evidence = Evidence(
        asset_id=in_b.id,
        title="t",
        filename="f",
        content_type="text/plain",
        size=1,
        sha256="0" * 64,
        storage_path="x",
    )
    db.add(evidence)
    analyst = User(
        username="ana",
        role=UserRole.ANALYST.value,
        password_hash=security.hash_password(PASSWORD),
        must_change_password=False,
        all_clients=False,
        see_unassigned=False,
    )
    admin = User(
        username="admin",
        role=UserRole.ADMIN.value,
        password_hash=security.hash_password(PASSWORD),
        must_change_password=False,
        all_clients=False,  # se ignora: un admin ve siempre todo
    )
    db.add_all([analyst, admin])
    await db.flush()
    db.add(UserClient(user_id=analyst.id, client_id=a.id))
    await db.commit()
    return {
        "a": a.id,
        "b": b.id,
        "in_a": in_a.id,
        "in_b": in_b.id,
        "loose": loose.id,
        "ioc": ioc.id,
        "only_b": only_b.id,
        "evidence": evidence.id,
        "analyst": analyst.id,
    }


async def test_listados_y_rutas(api, world):
    async with login("ana") as c:
        assets = (await c.get("/api/v1/assets")).json()
        assert [x["id"] for x in assets["items"]] == [str(world["in_a"])]
        assert [x["name"] for x in (await c.get("/api/v1/clients")).json()] == ["A"]
        # Lo de otro cliente o sin cliente: 404, como si no existiera.
        assert (await c.get(f"/api/v1/assets/{world['in_b']}")).status_code == 404
        assert (await c.get(f"/api/v1/assets/{world['loose']}/history")).status_code == 404
        assert (await c.get(f"/api/v1/clients/{world['b']}")).status_code == 404
        # El fichero no existe en disco: el 404 tiene que venir de la visibilidad, no de ahí.
        res = await c.get(f"/api/v1/evidence/{world['evidence']}/file")
        assert res.status_code == 404 and res.json()["detail"] == "Not found"
        assert (await c.get(f"/api/v1/assets/{world['in_a']}")).status_code == 200

    async with login("admin") as c:
        assert (await c.get("/api/v1/assets")).json()["total"] == 3


async def test_sin_cliente_solo_si_se_marca(api, db, world):
    analyst = await db.get(User, world["analyst"])
    analyst.see_unassigned = True
    await db.commit()
    async with login("ana") as c:
        ids = {x["id"] for x in (await c.get("/api/v1/assets")).json()["items"]}
        assert ids == {str(world["in_a"]), str(world["loose"])}


async def test_alta_y_cambio_de_cliente(api, world):
    async with login("ana") as c:
        new = {"type": "domain", "value": "nuevo.example", "status": "detected"}
        res = await c.post("/api/v1/assets", json={**new, "client_id": str(world["b"])})
        assert res.status_code == 409 and "no existe" in res.json()["detail"]
        res = await c.post("/api/v1/assets", json=new)  # sin cliente: no lo ve
        assert res.status_code == 409
        res = await c.post("/api/v1/assets", json={**new, "client_id": str(world["a"])})
        assert res.status_code == 201
        res = await c.patch(f"/api/v1/assets/{world['in_a']}", json={"client_id": None})
        assert res.status_code == 409


async def test_acciones_en_masa(api, world):
    async with login("ana") as c:
        res = await c.post(
            "/api/v1/assets/bulk/patch",
            json={"ids": [str(world["in_a"]), str(world["in_b"])], "note": "x"},
        )
        body = res.json()
        assert body["applied"] == 1 and body["missing"] == [str(world["in_b"])]


async def test_iocs(api, world):
    async with login("ana") as c:
        page = (await c.get("/api/v1/iocs")).json()
        assert [i["value"] for i in page["items"]] == ["203.0.113.7"]
        # Solo sus avistamientos.
        assert [s["asset_id"] for s in page["items"][0]["sightings"]] == [str(world["in_a"])]
        assert (await c.get(f"/api/v1/iocs/{world['only_b']}")).status_code == 404
        # Filtrar por un cliente que no ve no revela nada.
        assert (await c.get(f"/api/v1/iocs?client_id={world['b']}")).json()["total"] == 0
        res = await c.get("/api/v1/iocs/export?format=csv&max_tlp=amber")
        assert "203.0.113.8" not in res.text
        # La última columna (avistamientos) cuenta solo los visibles.
        assert res.text.strip().splitlines()[-1].endswith(",1")
        res = await c.post(
            "/api/v1/iocs",
            json={"type": "ip", "value": "198.51.100.1", "asset_id": str(world["in_b"])},
        )
        assert res.status_code == 404


async def test_ver_todo_no_cambia_la_bd(api, db, world):
    """Recortar los avistamientos al leer no los borra."""
    async with login("ana") as c:
        await c.get("/api/v1/iocs")
    count = len((await db.execute(select(IocSighting))).scalars().all())
    assert count == 4


async def test_gestion_de_visibilidad(api, db, world):
    async with login("admin") as c:
        res = await c.patch(
            f"/api/v1/users/{world['analyst']}",
            json={"client_ids": [str(world["a"]), str(world["b"])], "see_unassigned": True},
        )
        assert res.status_code == 200, res.text
        assert set(res.json()["client_ids"]) == {str(world["a"]), str(world["b"])}
    async with login("ana") as c:
        me = (await c.get("/api/v1/auth/me")).json()
        assert me["sees_all_clients"] is False
        assert (await c.get("/api/v1/assets")).json()["total"] == 3
