"""Autenticación, permisos por rol, gestión de usuarios y auditoría, a través de la API (con la BD
de pruebas: `get_db` se sustituye por la fixture `db`)."""

import io
import json
import zipfile
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core import security
from app.core.audit import category_for
from app.core.config import settings
from app.core.database import get_db
from app.main import app
from app.models.asset import Asset, AssetStatus, AssetType
from app.models.asset_status_change import AssetStatusChange
from app.models.audit import AccessLogEntry, AuditCategory, AuditEvent
from app.models.ioc import Ioc, IocSighting
from app.models.user import User, UserRole
from app.schemas.asset import AssetStatusUpdate
from app.services import asset_service, audit_service, tool_service, user_service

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


def client() -> AsyncClient:
    # https: la cookie de sesión es `Secure`.
    return AsyncClient(transport=ASGITransport(app=app), base_url="https://test")


async def add_user(db, username: str, role: UserRole, **fields) -> User:
    fields.setdefault("must_change_password", False)
    user = User(
        username=username,
        role=role.value,
        password_hash=security.hash_password(PASSWORD),
        **fields,
    )
    db.add(user)
    await db.commit()
    return user


@asynccontextmanager
async def login(username: str) -> AsyncIterator[AsyncClient]:
    async with client() as c:
        res = await c.post("/api/v1/auth/login", json={"username": username, "password": PASSWORD})
        assert res.status_code == 200, res.text
        yield c


async def test_sin_sesion_401_y_health_abierto(api):
    async with client() as c:
        assert (await c.get("/api/v1/assets")).status_code == 401
        assert (await c.get("/api/v1/health")).status_code == 200


async def test_login_correcto_e_incorrecto(api, db):
    await add_user(db, "ana", UserRole.READER)
    async with client() as c:
        bad = await c.post("/api/v1/auth/login", json={"username": "ana", "password": "x"})
        assert bad.status_code == 401
        nobody = await c.post("/api/v1/auth/login", json={"username": "nadie", "password": "x"})
        assert nobody.json()["detail"] == bad.json()["detail"]
    async with login("ANA") as c:  # el usuario no distingue mayúsculas
        me = (await c.get("/api/v1/auth/me")).json()
        assert me["role"] == "reader" and me["permissions"] == []
        assert (await c.post("/api/v1/auth/logout")).status_code == 204
        assert (await c.get("/api/v1/auth/me")).status_code == 401


async def test_bloqueo_tras_fallos(api, db, monkeypatch):
    monkeypatch.setattr(settings, "login_max_failures", 3)
    await add_user(db, "ana", UserRole.READER)
    async with client() as c:
        for _ in range(3):
            await c.post("/api/v1/auth/login", json={"username": "ana", "password": "mal"})
        res = await c.post("/api/v1/auth/login", json={"username": "ana", "password": PASSWORD})
        assert res.status_code == 401 and "bloqueado" in res.json()["detail"]


async def test_desactivado_no_entra(api, db):
    await add_user(db, "ana", UserRole.READER, is_active=False)
    async with client() as c:
        res = await c.post("/api/v1/auth/login", json={"username": "ana", "password": PASSWORD})
        assert res.status_code == 401


async def test_contrasena_temporal_obliga_a_cambiarla(api, db):
    await add_user(db, "ana", UserRole.ANALYST, must_change_password=True)
    async with login("ana") as c:
        assert (await c.get("/api/v1/assets")).status_code == 403
        corta = await c.post(
            "/api/v1/auth/password",
            json={"current_password": PASSWORD, "new_password": "corta"},
        )
        assert corta.status_code == 422
        ok = await c.post(
            "/api/v1/auth/password",
            json={"current_password": PASSWORD, "new_password": "otra-contraseña-larga"},
        )
        assert ok.status_code == 200 and ok.json()["must_change_password"] is False
        assert (await c.get("/api/v1/assets")).status_code == 200


async def test_permisos_por_rol(api, db):
    await add_user(db, "lector", UserRole.READER)
    await add_user(db, "analista", UserRole.ANALYST)
    await add_user(db, "admin", UserRole.ADMIN)
    provider = {"name": "Proveedor X", "kinds": ["hosting"]}

    async with login("lector") as c:
        assert (await c.get("/api/v1/providers")).status_code == 200
        assert (await c.get("/api/v1/iocs/export/summary")).status_code == 200
        assert (await c.post("/api/v1/providers", json=provider)).status_code == 403
        assert (await c.post("/api/v1/clients", json={"name": "C"})).status_code == 403

    async with login("analista") as c:
        res = await c.post("/api/v1/providers", json=provider)
        assert res.status_code == 201
        provider_id = res.json()["id"]
        assert (await c.delete(f"/api/v1/providers/{provider_id}")).status_code == 403
        assert (await c.post("/api/v1/clients", json={"name": "C"})).status_code == 403
        assert (await c.put("/api/v1/settings", json={})).status_code == 403
        assert (await c.post("/api/v1/assets/bulk/delete", json={"ids": []})).status_code == 403
        assert (await c.get("/api/v1/users")).status_code == 403

    async with login("admin") as c:
        assert (await c.delete(f"/api/v1/providers/{provider_id}")).status_code == 204
        assert (await c.post("/api/v1/clients", json={"name": "C"})).status_code == 201
        assert (await c.get("/api/v1/audit")).status_code == 200


async def _ioc_with_sightings(db, count: int) -> Ioc:
    ioc = Ioc(type="domain", value="malo.example")
    db.add(ioc)
    for i in range(count):
        asset = Asset(type=AssetType.DOMAIN, value=f"a{i}.example")
        db.add(asset)
        await db.flush()
        db.add(IocSighting(ioc=ioc, asset_id=asset.id, source="manual"))
    await db.commit()
    return ioc


async def test_borrar_iocs_solo_con_permiso(api, db):
    await add_user(db, "analista", UserRole.ANALYST)
    await add_user(db, "borrador", UserRole.ANALYST, extra_permissions=["ioc.delete"])
    ioc_id = (await _ioc_with_sightings(db, 2)).id
    sightings = (
        await db.execute(select(IocSighting.asset_id).where(IocSighting.ioc_id == ioc_id))
    ).scalars().all()

    async with login("analista") as c:
        assert (await c.delete(f"/api/v1/iocs/{ioc_id}")).status_code == 403
        # Quitar un avistamiento que no es el último, sí; el último borraría el IOC: no.
        first, last = sightings
        assert (await c.delete(f"/api/v1/iocs/{ioc_id}/sightings/{first}")).status_code == 204
        res = await c.delete(f"/api/v1/iocs/{ioc_id}/sightings/{last}")
        assert res.status_code == 403
    assert await db.get(Ioc, ioc_id) is not None

    async with login("borrador") as c:
        assert (await c.delete(f"/api/v1/iocs/{ioc_id}")).status_code == 204


async def test_reglas_entre_admins_y_masters(api, db):
    master = await add_user(db, "master", UserRole.MASTER)
    admin = await add_user(db, "admin", UserRole.ADMIN)
    new = {"username": "nuevo", "password": "una-contraseña-larga"}

    async with login("admin") as c:
        assert (await c.post("/api/v1/users", json={**new, "role": "master"})).status_code == 403
        res = await c.post("/api/v1/users", json={**new, "role": "admin"})
        assert res.status_code == 201 and res.json()["must_change_password"] is True
        assert (await c.patch(f"/api/v1/users/{master.id}", json={"display_name": "X"})).status_code == 403
        assert (await c.patch(f"/api/v1/users/{admin.id}", json={"role": "reader"})).status_code == 403
        # Permisos adicionales: solo los que admite el rol.
        res = await c.post(
            "/api/v1/users",
            json={**new, "username": "lector2", "role": "reader", "extra_permissions": ["ioc.delete"]},
        )
        assert res.status_code == 422

    async with login("master") as c:
        res = await c.post("/api/v1/users", json={**new, "username": "master2", "role": "master"})
        assert res.status_code == 201
        # El último master activo no se puede quitar; con otro, sí.
        assert (await c.patch(f"/api/v1/users/{master.id}", json={"is_active": False})).status_code == 403
        master2 = res.json()["id"]
        assert (await c.patch(f"/api/v1/users/{master2}", json={"is_active": False})).status_code == 200


async def test_ultimo_master(db):
    master = await add_user(db, "master", UserRole.MASTER)
    other = await add_user(db, "otro", UserRole.MASTER)
    from app.schemas.user import UserUpdate

    await user_service.update_user(db, other, master, UserUpdate(is_active=False))
    with pytest.raises(user_service.UserValidationError):
        await user_service.update_user(db, master, other, UserUpdate(role=UserRole.ADMIN))


async def test_desactivar_cierra_sus_sesiones(api, db):
    await add_user(db, "admin", UserRole.ADMIN)
    ana = await add_user(db, "ana", UserRole.ANALYST)
    async with login("ana") as ana_client, login("admin") as admin_client:
        assert (await ana_client.get("/api/v1/assets")).status_code == 200
        res = await admin_client.patch(f"/api/v1/users/{ana.id}", json={"is_active": False})
        assert res.status_code == 200
        assert (await ana_client.get("/api/v1/assets")).status_code == 401


async def test_auditoria(api, db):
    await add_user(db, "analista", UserRole.ANALYST)
    async with client() as c:
        await c.post("/api/v1/auth/login", json={"username": "analista", "password": "mal"})
    async with login("analista") as c:
        await c.post("/api/v1/clients", json={"name": "C"})  # 403
        await c.get("/api/v1/assets")  # las lecturas normales no se anotan
    events = (await db.execute(select(AuditEvent).order_by(AuditEvent.at))).scalars().all()
    assert [(e.action, e.username, e.status_code) for e in events] == [
        ("login", "analista", 401),
        ("login", "analista", 200),
        ("create_client", "analista", 403),
    ]


async def test_autor_en_el_historial(db):
    user = await add_user(db, "ana", UserRole.ANALYST, display_name="Ana Pérez")
    asset = Asset(type=AssetType.DOMAIN, value="x.example")
    db.add(asset)
    await db.commit()
    await asset_service.change_status(
        db, asset, AssetStatusUpdate(status=AssetStatus.CONFIRMED), actor=user
    )
    change = (await db.execute(select(AssetStatusChange))).scalar_one()
    assert (change.actor_id, change.actor_name) == (user.id, "Ana Pérez")


async def test_master_inicial_por_defecto(db, monkeypatch):
    """Sin MASTER_PASSWORD: admin / admin, sin obligar a cambiarla pero con aviso."""
    monkeypatch.setattr(settings, "master_username", "admin")
    monkeypatch.setattr(settings, "master_password", None)
    assert await user_service.ensure_master(db) == ("admin", True)
    user = (await db.execute(select(User))).scalar_one()
    assert user.role == "master" and not user.must_change_password
    assert security.verify_password(user.password_hash, "admin")
    assert user_service.uses_default_password(user)
    assert await user_service.default_password_users(db) == ["admin"]
    # Idempotente: con un master activo no hace nada.
    assert await user_service.ensure_master(db) is None


async def test_master_inicial_con_contrasena(db, monkeypatch):
    monkeypatch.setattr(settings, "master_username", "jefe")
    monkeypatch.setattr(settings, "master_password", "una-clave-muy-larga")
    assert await user_service.ensure_master(db) == ("jefe", False)
    user = (await db.execute(select(User))).scalar_one()
    assert user.must_change_password
    assert security.verify_password(user.password_hash, "una-clave-muy-larga")
    assert not user_service.uses_default_password(user)
    assert await user_service.default_password_users(db) == []


async def test_aviso_contrasena_por_defecto_en_me(api, db, monkeypatch):
    monkeypatch.setattr(settings, "master_username", "admin")
    monkeypatch.setattr(settings, "master_password", None)
    await user_service.ensure_master(db)
    async with client() as c:
        assert (await c.post(
            "/api/v1/auth/login", json={"username": "admin", "password": "admin"}
        )).status_code == 200
        assert (await c.get("/api/v1/auth/me")).json()["default_password"] is True
        res = await c.post(
            "/api/v1/auth/password",
            json={"current_password": "admin", "new_password": "otra-clave-muy-larga"},
        )
        assert res.status_code == 200 and res.json()["default_password"] is False


async def test_reglas_del_ciclo_de_vida_solo_con_configuracion(api, db):
    rule = {
        "name": "Caída",
        "from_statuses": ["requested"],
        "to_status": "taken_down",
        "conditions": [{"signal": "http_class", "values": ["4xx"]}],
    }
    await add_user(db, "analista", UserRole.ANALYST)
    await add_user(db, "jefa", UserRole.ADMIN)
    async with login("analista") as c:
        assert (await c.get("/api/v1/lifecycle/rules")).status_code == 200
        assert (await c.post("/api/v1/lifecycle/rules", json=rule)).status_code == 403
    async with login("jefa") as c:
        created = await c.post("/api/v1/lifecycle/rules", json=rule)
        assert created.status_code == 201, created.text
        rule_id = created.json()["id"]
        res = await c.put(f"/api/v1/lifecycle/rules/{rule_id}", json=rule | {"action": "apply"})
        assert res.json()["action"] == "apply"
        assert (await c.put("/api/v1/lifecycle/rules/order", json={"ids": [rule_id]})).is_success
        assert (await c.delete(f"/api/v1/lifecycle/rules/{rule_id}")).status_code == 204
        assert (await c.get("/api/v1/lifecycle/rules")).json() == []


# --- Registros de auditoría y de acceso -----------------------------------------------


def test_cada_accion_a_su_registro():
    assert category_for("login") == AuditCategory.USERS
    assert category_for("create_user") == AuditCategory.USERS
    assert category_for("put_settings") == AuditCategory.ADMIN
    assert category_for("update_tool_config") == AuditCategory.ADMIN
    assert category_for("create_lifecycle_rule") == AuditCategory.ADMIN
    assert category_for("create_client") == AuditCategory.ADMIN
    assert category_for("create_asset") == AuditCategory.ACTIVITY
    assert category_for("run_asset_tool") == AuditCategory.ACTIVITY


async def test_registros_por_categoria_y_acceso(api, db):
    await add_user(db, "jefa", UserRole.ADMIN)
    async with client() as c:
        await c.get("/api/v1/assets")  # sin sesión: 401, solo en acceso
    async with login("jefa") as c:
        await c.post("/api/v1/clients", json={"name": "Acme"})
        await c.post("/api/v1/assets", json={"type": "domain", "value": "phish.example"})
        await c.get("/api/v1/assets?q=phish", headers={"User-Agent": "prueba/1.0"})

        users = (await c.get("/api/v1/audit", params={"category": "users"})).json()
        assert [e["action"] for e in users["items"]] == ["login"]
        admin = (await c.get("/api/v1/audit", params={"category": "admin"})).json()
        assert [e["action"] for e in admin["items"]] == ["create_client"]
        activity = (await c.get("/api/v1/audit", params={"category": "activity"})).json()
        assert [e["action"] for e in activity["items"]] == ["create_asset"]
        assert (await c.get("/api/v1/audit/actions", params={"category": "admin"})).json() == [
            "create_client"
        ]

        access = (await c.get("/api/v1/audit/access", params={"q": "q=phish"})).json()
        [entry] = access["items"]
        assert entry["method"] == "GET" and entry["status_code"] == 200
        assert entry["username"] == "jefa" and entry["user_agent"] == "prueba/1.0"
        assert entry["line"].startswith("127.0.0.1 - jefa [")
        assert '"GET /api/v1/assets?q=phish HTTP/1.1" 200' in entry["line"]

        anonymous = (await c.get("/api/v1/audit/access", params={"anonymous": "true"})).json()
        assert [(e["path"], e["status_code"]) for e in anonymous["items"]] == [
            ("/api/v1/assets", 401)
        ]
        errors = (await c.get("/api/v1/audit/access", params={"status": "4xx"})).json()
        assert {e["status_code"] for e in errors["items"]} == {401}

        res = await c.get("/api/v1/audit/access/export", params={"status": "4xx"})
        assert res.status_code == 200
        assert res.headers["content-disposition"].startswith('attachment; filename="access-')
        assert res.text.splitlines()[0].startswith('127.0.0.1 - - [')
        assert '"GET /api/v1/assets HTTP/1.1" 401' in res.text


async def test_solo_admins(api, db):
    await add_user(db, "ana", UserRole.ANALYST)
    async with login("ana") as c:
        assert (await c.get("/api/v1/audit")).status_code == 403
        assert (await c.get("/api/v1/audit/access")).status_code == 403
        assert (await c.get("/api/v1/audit/access/export")).status_code == 403
        res = await c.get("/api/v1/audit/download", params={"log": "all"})
        assert res.status_code == 403


async def test_descarga_de_registros(api, db, monkeypatch):
    # Lotes pequeños para comprobar que la lectura por lotes no pierde ni repite filas.
    monkeypatch.setattr(audit_service, "_BATCH", 2)
    # Una sesión por petición, como en producción: la descarga sigue leyendo mientras el
    # middleware de auditoría escribe, y con la sesión compartida de `api` chocarían.
    sessions = async_sessionmaker(db.bind, expire_on_commit=False)

    async def per_request() -> AsyncIterator:
        async with sessions() as session:
            yield session

    app.dependency_overrides[get_db] = per_request
    await add_user(db, "jefa", UserRole.ADMIN)
    base = datetime(2026, 1, 1, tzinfo=UTC)
    db.add_all(
        [
            AuditEvent(
                at=base + timedelta(days=i), action="create_asset", category="activity",
                method="POST", path=f"/api/v1/assets/{i}", status_code=201, username="ana",
            )
            for i in range(5)
        ]
        + [
            AccessLogEntry(
                at=base + timedelta(days=i), method="GET", path=f"/p{i}", status_code=200,
                ip="10.0.0.1",
            )
            for i in range(5)
        ]
    )
    await db.commit()
    async with login("jefa") as c:
        res = await c.get("/api/v1/audit/download", params={"log": "activity"})
        assert res.status_code == 200
        assert 'filename="audit-activity-inicio_' in res.headers["content-disposition"]
        lines = [json.loads(x) for x in res.text.splitlines()]
        assert [x["path"] for x in lines] == [f"/api/v1/assets/{i}" for i in range(5)]
        assert lines[0]["at"] == "2026-01-01T00:00:00Z" and lines[0]["username"] == "ana"

        rango = {
            "since": (base + timedelta(days=1)).isoformat(),
            "until": (base + timedelta(days=3)).isoformat(),
        }
        res = await c.get("/api/v1/audit/download", params={"log": "access", **rango})
        assert 'filename="access-20260102-000000_20260104-000000.log"' in (
            res.headers["content-disposition"]
        )
        assert [line.split('"')[1] for line in res.text.splitlines()] == [
            "GET /p1 HTTP/1.1", "GET /p2 HTTP/1.1"
        ]

        res = await c.get("/api/v1/audit/download", params={"log": "all", **rango})
        archive = zipfile.ZipFile(io.BytesIO(res.content))
        assert sorted(archive.namelist()) == [
            "access.log", "audit-activity.jsonl", "audit-admin.jsonl", "audit-users.jsonl"
        ]
        assert len(archive.read("audit-activity.jsonl").splitlines()) == 2
        assert archive.read("audit-admin.jsonl") == b""

        al_reves = {"since": rango["until"], "until": rango["since"]}
        res = await c.get("/api/v1/audit/download", params={"log": "users", **al_reves})
        assert res.status_code == 422
    # La descarga queda en el registro de administración.
    actions = (
        await db.execute(select(AuditEvent.action).where(AuditEvent.category == "admin"))
    ).scalars().all()
    assert "download_audit_log" in actions


async def test_limpieza_del_registro_de_acceso(db):
    now = datetime.now(UTC)
    db.add_all(
        [
            AccessLogEntry(at=now - timedelta(days=40), method="GET", path="/a", status_code=200),
            AccessLogEntry(at=now - timedelta(days=5), method="GET", path="/b", status_code=200),
        ]
    )
    await db.commit()
    assert await audit_service.purge_access(db, 30, now=now) == 1
    rest = (await db.execute(select(AccessLogEntry.path))).scalars().all()
    assert rest == ["/b"]
    # La auditoría no se toca.
    assert (await db.execute(select(AuditEvent))).scalars().all() == []
