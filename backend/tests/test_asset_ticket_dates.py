"""Ticket y fechas de solicitud y retirada del activo (a mano o automáticas) y columnas de la lista
de activos en la configuración general."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from app.core import security
from app.core.database import get_db
from app.main import app
from app.models.app_settings import DEFAULT_ASSET_LIST_COLUMNS
from app.models.asset import Asset, AssetStatus, AssetType
from app.models.user import User, UserRole
from app.schemas.app_settings import AppSettingsRead, AppSettingsUpdate
from app.schemas.asset import AssetPatch, AssetStatusUpdate
from app.services import asset_service, settings_service, tool_service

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


async def add_user(db, username: str, role: UserRole) -> None:
    db.add(
        User(
            username=username,
            role=role.value,
            password_hash=security.hash_password(PASSWORD),
            must_change_password=False,
        )
    )
    await db.commit()


async def new_asset(db, value="phish.example") -> Asset:
    asset = Asset(type=AssetType.DOMAIN, value=value)
    db.add(asset)
    await db.commit()
    return asset


def case_body() -> dict:
    return {
        "route_kind": "registrar",
        "provider_name": "Registrador Ejemplo",
        "channel_kind": "email",
        "channel_value": "abuse@registrador.example",
    }


async def test_retirado_se_rellena_al_pasar_a_retirado_y_se_conserva(db):
    asset = await new_asset(db)
    assert asset.taken_down_at is None
    asset = await asset_service.change_status(
        db, asset, AssetStatusUpdate(status=AssetStatus.TAKEN_DOWN)
    )
    first = asset.taken_down_at
    assert first is not None
    # Vuelve y se retira otra vez: se conserva la primera retirada.
    asset = await asset_service.change_status(
        db, asset, AssetStatusUpdate(status=AssetStatus.REACTIVATED)
    )
    asset = await asset_service.change_status(
        db, asset, AssetStatusUpdate(status=AssetStatus.TAKEN_DOWN)
    )
    assert asset.taken_down_at == first


async def test_retirado_a_mano_no_se_pisa(db):
    asset = await new_asset(db)
    manual = datetime(2026, 1, 2, 3, 4, tzinfo=UTC)
    asset = await asset_service.patch_asset(db, asset, AssetPatch(taken_down_at=manual))
    asset = await asset_service.change_status(
        db, asset, AssetStatusUpdate(status=AssetStatus.TAKEN_DOWN)
    )
    assert asset.taken_down_at == manual


async def test_solicitado_con_el_primer_caso(api, db):
    await add_user(db, "ana", UserRole.ANALYST)
    asset = await new_asset(db)
    url = f"/api/v1/assets/{asset.id}"
    async with login("ana") as c:
        assert (await c.get(url)).json()["requested_at"] is None
        await c.post(f"{url}/cases", json=case_body())
        first = (await c.get(url)).json()["requested_at"]
        assert first is not None
        await c.post(f"{url}/cases", json=case_body())
        assert (await c.get(url)).json()["requested_at"] == first

        # A mano se cambia y se vacía; con un caso nuevo, vacía, vuelve a rellenarse.
        res = await c.patch(url, json={"requested_at": "2026-01-01T00:00:00Z"})
        assert res.json()["requested_at"].startswith("2026-01-01T00:00:00")
        assert (await c.patch(url, json={"requested_at": None})).json()["requested_at"] is None
        await c.post(f"{url}/cases", json=case_body())
        assert (await c.get(url)).json()["requested_at"] is not None


async def test_ticket_a_mano_buscable_y_ordenable(api, db):
    await add_user(db, "ana", UserRole.ANALYST)
    a = await new_asset(db, "uno.example")
    b = await new_asset(db, "dos.example")
    async with login("ana") as c:
        res = await c.patch(f"/api/v1/assets/{a.id}", json={"ticket": "  INC-0042  "})
        assert res.json()["ticket"] == "INC-0042"
        await c.patch(f"/api/v1/assets/{b.id}", json={"ticket": "INC-0007"})
        found = (await c.get("/api/v1/assets", params={"q": "inc-0042"})).json()
        assert [i["value"] for i in found["items"]] == ["uno.example"]
        ordered = (await c.get("/api/v1/assets", params={"sort": "ticket", "order": "asc"})).json()
        assert [i["ticket"] for i in ordered["items"]] == ["INC-0007", "INC-0042"]
        for key in ("requested_at", "taken_down_at"):
            assert (await c.get("/api/v1/assets", params={"sort": key})).status_code == 200
        # Vacío lo borra; demasiado largo, 422.
        assert (await c.patch(f"/api/v1/assets/{a.id}", json={"ticket": " "})).json()["ticket"] is None
        res = await c.patch(f"/api/v1/assets/{a.id}", json={"ticket": "x" * 501})
        assert res.status_code == 422


def test_fechas_en_el_futuro_se_rechazan():
    future = datetime.now(UTC) + timedelta(days=1)
    with pytest.raises(ValidationError):
        AssetPatch(requested_at=future)
    with pytest.raises(ValidationError):
        AssetPatch(taken_down_at=future)


async def test_columnas_de_la_lista(api, db):
    row = await settings_service.get(db)
    assert row.asset_list_columns == DEFAULT_ASSET_LIST_COLUMNS
    for key in ("ticket", "requested_at", "taken_down_at"):
        assert key in row.asset_list_columns

    base = AppSettingsUpdate.model_validate(row, from_attributes=True).model_dump(mode="json")
    await add_user(db, "jefa", UserRole.ADMIN)
    await add_user(db, "ana", UserRole.ANALYST)
    async with login("jefa") as admin, login("ana") as analyst:
        chosen = ["value", "status", "ticket"]
        res = await analyst.put("/api/v1/settings", json={**base, "asset_list_columns": chosen})
        assert res.status_code == 403
        res = await admin.put("/api/v1/settings", json={**base, "asset_list_columns": chosen})
        assert res.status_code == 200, res.text
        assert (await analyst.get("/api/v1/settings")).json()["asset_list_columns"] == chosen

        # Sin el campo, no cambian.
        without = {k: v for k, v in base.items() if k != "asset_list_columns"}
        res = await admin.put("/api/v1/settings", json=without)
        assert res.json()["asset_list_columns"] == chosen

        for bad in (["status"], ["value", "value"], ["value", "nope"]):
            res = await admin.put("/api/v1/settings", json={**base, "asset_list_columns": bad})
            assert res.status_code == 422, bad


def test_al_leer_se_quitan_las_columnas_que_ya_no_existen():
    read = AppSettingsRead.model_validate(
        {
            "schedule_inactivity_days": 30,
            "recent_registration_days": 90,
            "evidence_max_mb": 50,
            "ioc_default_tlp": "amber",
            "access_log_days": 30,
            "asset_list_columns": ["status", "antigua", "status"],
        }
    )
    assert read.asset_list_columns == ["value", "status"]


def rows(res) -> list[list[str]]:
    import csv
    import io

    assert res.headers["content-type"].startswith("text/csv")
    assert "attachment" in res.headers["content-disposition"]
    text = res.content.decode("utf-8")
    assert text.startswith("\ufeff")  # BOM para Excel.
    return list(csv.reader(io.StringIO(text[1:])))


async def test_exportar_csv_con_filtros_orden_y_columnas(api, db):
    await add_user(db, "lector", UserRole.READER)
    a = await new_asset(db, "uno.example")
    await new_asset(db, "dos.example")
    other = Asset(type=AssetType.URL, value="https://tres.example/=x")
    db.add(other)
    a.ticket = "=HYPERLINK(1)"
    a.status = AssetStatus.TAKEN_DOWN
    a.taken_down_at = datetime(2026, 3, 4, 5, 6, 7, tzinfo=UTC)
    await db.commit()
    async with login("lector") as c:
        # Todas las columnas, con los filtros de la lista (solo dominios) y su orden.
        res = await c.get(
            "/api/v1/assets/export", params={"type": "domain", "sort": "value", "order": "asc"}
        )
        assert res.status_code == 200, res.text
        header, *body = rows(res)
        assert header[:4] == ["ID", "Periódicas", "Tipo", "Valor"]
        assert len(header) == len(DEFAULT_ASSET_LIST_COLUMNS)
        assert [r[3] for r in body] == ["dos[.]example", "uno[.]example"]
        uno = dict(zip(header, body[1], strict=True))
        assert uno["Estado"] == "Retirado"
        assert uno["Tipo"] == "Dominio"
        assert uno["Ticket"] == "'=HYPERLINK(1)"  # Sin fórmulas al abrirlo.
        assert uno["Retirado (UTC)"] == "2026-03-04 05:06:07"
        assert uno["En línea"] == "Sin comprobar"
        assert uno["ID"] == str(a.number)

        # Solo las columnas pedidas, en su orden.
        res = await c.get(
            "/api/v1/assets/export", params={"columns": "ticket,value", "q": "uno"}
        )
        assert rows(res) == [["Ticket", "Valor"], ["'=HYPERLINK(1)", "uno[.]example"]]

        res = await c.get("/api/v1/assets/export", params={"columns": "value,nope"})
        assert res.status_code == 422
        res = await c.get("/api/v1/assets/export", params={"columns": "value,value"})
        assert res.status_code == 422


async def test_filtra_por_varios_estados_en_lista_y_exportacion(api, db):
    await add_user(db, "lector", UserRole.READER)
    for value, st in [
        ("det.example", AssetStatus.DETECTED),
        ("conf.example", AssetStatus.CONFIRMED),
        ("ret.example", AssetStatus.TAKEN_DOWN),
    ]:
        a = await new_asset(db, value)
        a.status = st
    await db.commit()
    params = {"status": "detected,confirmed", "sort": "value", "order": "asc"}
    async with login("lector") as c:
        res = await c.get("/api/v1/assets", params=params)
        assert res.status_code == 200, res.text
        assert res.json()["total"] == 2
        assert [a["value"] for a in res.json()["items"]] == ["conf.example", "det.example"]

        # Un solo estado sigue funcionando.
        res = await c.get("/api/v1/assets", params={"status": "taken_down"})
        assert [a["value"] for a in res.json()["items"]] == ["ret.example"]

        res = await c.get("/api/v1/assets/export", params={**params, "columns": "value"})
        assert rows(res) == [["Valor"], ["conf[.]example"], ["det[.]example"]]

        res = await c.get("/api/v1/assets", params={"status": "detected,nope"})
        assert res.status_code == 422
