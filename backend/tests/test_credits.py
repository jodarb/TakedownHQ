"""Clientes con créditos: periodos, consumo (bolsa, periódica con y sin acumular), «no consume
crédito», configuración general y permisos de la API."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core import security
from app.core.database import get_db
from app.main import app
from app.models.asset import Asset, AssetType
from app.models.asset_status_change import AssetHistoryField, AssetStatusChange
from app.models.client import Client
from app.models.client_credit import ClientCredit, CreditMode, CreditPeriod
from app.models.user import User, UserRole
from app.schemas.asset import AssetPatch
from app.schemas.credit import ClientCreditUpdate, CreditDefaults, CreditSettingsUpdate
from app.services import asset_service, credit_service, tool_service
from app.services.exceptions import ConflictError

PASSWORD = "contraseña-de-prueba"


@pytest.fixture(autouse=True)
def no_queue(monkeypatch):
    monkeypatch.setattr(tool_service.celery_app, "send_task", lambda *a, **kw: None)


def utc(*args: int) -> datetime:
    return datetime(*args, tzinfo=UTC)


def test_periodos_naturales():
    at = utc(2026, 5, 17, 13)
    assert credit_service.period_bounds(CreditPeriod.MONTH, at) == (utc(2026, 5, 1), utc(2026, 6, 1))
    assert credit_service.period_bounds(CreditPeriod.QUARTER, at) == (
        utc(2026, 4, 1),
        utc(2026, 7, 1),
    )
    assert credit_service.period_bounds(CreditPeriod.YEAR, at) == (utc(2026, 1, 1), utc(2027, 1, 1))
    # Diciembre: el siguiente mes es enero del año siguiente.
    assert credit_service.period_bounds(CreditPeriod.MONTH, utc(2026, 12, 31))[1] == utc(2027, 1, 1)
    assert credit_service.periods_since(CreditPeriod.MONTH, utc(2026, 1, 20), at) == 5
    assert credit_service.periods_since(CreditPeriod.QUARTER, utc(2025, 12, 1), at) == 3


async def _client_with_assets(db, created: list[datetime], exempt: int = 0) -> Client:
    client = Client(name=f"C{len(created)}-{datetime.now(UTC).timestamp()}")
    db.add(client)
    await db.flush()
    for i, at in enumerate(created):
        asset = Asset(
            type=AssetType.DOMAIN,
            value=f"a{i}.example",
            client_id=client.id,
            credit_exempt=i < exempt,
        )
        asset.created_at = at
        db.add(asset)
    await db.commit()
    return client


async def test_bolsa_fija(db):
    now = datetime.now(UTC)
    client = await _client_with_assets(
        db, [now - timedelta(days=40), now - timedelta(days=2), now - timedelta(hours=1)]
    )
    # El primero es anterior a «Contar desde»: no cuenta.
    db.add(
        ClientCredit(
            client_id=client.id, mode="fixed", amount=10, starts_at=now - timedelta(days=30)
        )
    )
    await db.commit()
    status = (await credit_service.statuses(db, [client.id]))[client.id]
    assert (status.available, status.used, status.remaining) == (10, 2, 8)
    assert status.period_end is None


async def test_no_consume_credito(db):
    now = datetime.now(UTC)
    client = await _client_with_assets(db, [now - timedelta(hours=2)] * 3, exempt=2)
    db.add(ClientCredit(client_id=client.id, mode="fixed", amount=1, starts_at=now - timedelta(days=1)))
    await db.commit()
    assert (await credit_service.statuses(db, [client.id]))[client.id].used == 1


async def test_periodica_sin_acumular(db):
    now = utc(2026, 5, 17, 12)
    client = await _client_with_assets(
        db, [utc(2026, 4, 10), utc(2026, 4, 20), utc(2026, 5, 2), utc(2026, 5, 16)]
    )
    db.add(
        ClientCredit(
            client_id=client.id,
            mode="periodic",
            amount=3,
            period="month",
            starts_at=utc(2026, 3, 1),
        )
    )
    await db.commit()
    status = (await credit_service.statuses(db, [client.id], now=now))[client.id]
    # Solo cuentan los de mayo; el contador vuelve a 3 cada mes.
    assert (status.available, status.used, status.remaining) == (3, 2, 1)
    assert (status.period_start, status.period_end) == (utc(2026, 5, 1), utc(2026, 6, 1))
    assert status.carried == 0


async def test_periodica_acumulando(db):
    now = utc(2026, 5, 17, 12)
    # Marzo: 1 de 3 (sobran 2). Abril: 4 de 5 (sobra 1). Mayo: 1 de 3 + 1 acumulado.
    client = await _client_with_assets(
        db,
        [utc(2026, 3, 5)] + [utc(2026, 4, d) for d in (2, 3, 4, 5)] + [utc(2026, 5, 3)],
    )
    db.add(
        ClientCredit(
            client_id=client.id,
            mode="periodic",
            amount=3,
            period="month",
            carry_over=True,
            starts_at=utc(2026, 3, 1),
        )
    )
    await db.commit()
    status = (await credit_service.statuses(db, [client.id], now=now))[client.id]
    assert (status.carried, status.available, status.used, status.remaining) == (1, 4, 1, 3)


async def test_cambiar_de_plan_reinicia_el_contador(db):
    client = await _client_with_assets(db, [])
    old = datetime.now(UTC) - timedelta(days=90)
    await credit_service.set_client(
        db, client.id, ClientCreditUpdate(mode=CreditMode.FIXED, amount=5, starts_at=old)
    )
    # Mismo plan con otra cantidad: conserva «Contar desde».
    status = await credit_service.set_client(
        db, client.id, ClientCreditUpdate(mode=CreditMode.FIXED, amount=8)
    )
    assert status.starts_at == old and status.amount == 8
    # Otro tipo de plan: cuenta desde ahora.
    status = await credit_service.set_client(
        db,
        client.id,
        ClientCreditUpdate(mode=CreditMode.PERIODIC, amount=8, period=CreditPeriod.YEAR),
    )
    assert status.starts_at > old + timedelta(days=89)


def test_periodica_sin_periodo_no_vale():
    with pytest.raises(ValueError):
        ClientCreditUpdate(mode=CreditMode.PERIODIC, amount=3)
    with pytest.raises(ValueError):
        ClientCreditUpdate(
            mode=CreditMode.FIXED, amount=3, starts_at=datetime.now(UTC) + timedelta(days=2)
        )


async def test_configuracion_general(db):
    a = await _client_with_assets(db, [])
    b = await _client_with_assets(db, [datetime.now(UTC)])
    with pytest.raises(ConflictError):
        await credit_service.apply_defaults(db)
    await credit_service.set_client(db, a.id, ClientCreditUpdate(mode=CreditMode.FIXED, amount=99))
    await credit_service.update_settings(
        db,
        CreditSettingsUpdate(
            enabled=True,
            defaults=CreditDefaults(
                mode=CreditMode.PERIODIC, amount=20, period=CreditPeriod.MONTH, apply_to_new=True
            ),
        ),
    )
    # Solo a los que no tienen: el de 99 se queda como estaba.
    assert await credit_service.apply_defaults(db, only_missing=True) == 1
    found = await credit_service.statuses(db, [a.id, b.id])
    assert found[a.id].amount == 99 and found[b.id].amount == 20
    # A todos: sustituye las particularidades.
    assert await credit_service.apply_defaults(db) == 2
    assert (await credit_service.statuses(db, [a.id]))[a.id].amount == 20


async def test_historial_al_marcar_no_consume(db):
    client = await _client_with_assets(db, [datetime.now(UTC)])
    asset = await db.scalar(select(Asset).where(Asset.client_id == client.id))
    asset = await asset_service.get_asset(db, asset.id)
    asset = await asset_service.patch_asset(db, asset, AssetPatch(credit_exempt=True))
    assert asset.credit_exempt is True
    entries = (
        await db.scalars(
            select(AssetStatusChange).where(
                AssetStatusChange.asset_id == asset.id,
                AssetStatusChange.field == AssetHistoryField.CREDIT,
            )
        )
    ).all()
    assert [(e.from_value, e.to_value) for e in entries] == [("counts", "exempt")]
    with pytest.raises(ValueError):
        AssetPatch(credit_exempt=None)


# --- API ---------------------------------------------------------------------------------------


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


async def _user(db, username: str, role: UserRole) -> None:
    db.add(
        User(
            username=username,
            role=role.value,
            password_hash=security.hash_password(PASSWORD),
            must_change_password=False,
        )
    )
    await db.commit()


async def test_api_solo_admins_configuran_y_todos_ven_el_consumo(db, api):
    await _user(db, "admin1", UserRole.ADMIN)
    await _user(db, "lector", UserRole.READER)
    await _user(db, "analista", UserRole.ANALYST)
    client = await _client_with_assets(db, [datetime.now(UTC)])
    client_id = str(client.id)

    async with login("analista") as c:
        assert (await c.get("/api/v1/credits")).status_code == 403
        res = await c.put(f"/api/v1/credits/clients/{client_id}", json={"mode": "fixed", "amount": 5})
        assert res.status_code == 403

    async with login("admin1") as c:
        res = await c.get("/api/v1/credits")
        assert res.status_code == 200 and res.json()["enabled"] is False
        res = await c.put(
            f"/api/v1/credits/clients/{client_id}",
            json={
                "mode": "fixed",
                "amount": 5,
                "starts_at": (datetime.now(UTC) - timedelta(days=1)).isoformat(),
            },
        )
        assert res.status_code == 200, res.text
        assert res.json()["remaining"] == 4

    # Desactivado (por defecto), nadie ve los créditos junto a los clientes.
    async with login("lector") as c:
        rows = {r["id"]: r for r in (await c.get("/api/v1/clients")).json()}
        assert rows[client_id]["credits"] is None

    async with login("admin1") as c:
        assert (await c.put("/api/v1/credits", json={"enabled": True})).status_code == 200
        assert (await c.get("/api/v1/settings")).json()["client_credits_enabled"] is True

    async with login("lector") as c:
        credits = {r["id"]: r for r in (await c.get("/api/v1/clients")).json()}[client_id]["credits"]
        assert (credits["used"], credits["remaining"]) == (1, 4)
