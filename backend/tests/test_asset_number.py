"""ID visible de los activos (`Asset.number`): incremental, generado por la BD, inmutable y sin
reutilizarse tras borrar."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.models.asset import Asset, AssetType
from app.services import asset_service, bulk_service, tool_service


@pytest.fixture(autouse=True)
def no_queue(monkeypatch):
    monkeypatch.setattr(tool_service.celery_app, "send_task", lambda *a, **kw: None)


async def add(db, value: str) -> Asset:
    asset = Asset(type=AssetType.DOMAIN, value=value)
    db.add(asset)
    await db.commit()
    await db.refresh(asset)
    return asset


async def test_es_incremental_y_no_se_reutiliza(db):
    a = await add(db, "a.com")
    b = await add(db, "b.com")
    assert b.number == a.number + 1
    await bulk_service.delete_assets(db, [b.id])
    c = await add(db, "c.com")
    assert c.number == b.number + 1


@pytest.mark.parametrize(
    ("new_value", "error"),
    [
        # La identidad GENERATED ALWAYS rechaza cualquier valor explícito…
        ("number + 100", "can only be updated to DEFAULT"),
        # …y el trigger, volver a generarlo (DEFAULT daría un número nuevo).
        ("DEFAULT", "no se puede cambiar"),
    ],
)
async def test_no_se_puede_cambiar_ni_con_sql(db, new_value, error):
    a = await add(db, "a.com")
    with pytest.raises(DBAPIError, match=error):
        await db.execute(text(f"UPDATE assets SET number = {new_value} WHERE id = :id"), {"id": a.id})
    await db.rollback()


async def test_no_se_puede_fijar_al_crear(db):
    with pytest.raises(DBAPIError):
        await db.execute(
            text(
                "INSERT INTO assets (id, number, type, value, status, status_changed_at, "
                "created_at, updated_at) VALUES (gen_random_uuid(), 999, 'domain', 'x.com', "
                "'detected', now(), now(), now())"
            )
        )
    await db.rollback()


async def test_se_busca_por_id(db):
    await add(db, "a.com")
    b = await add(db, "b.com")
    for q in (str(b.number), f"#{b.number}"):
        _, items = await asset_service.list_assets(db, q=q)
        assert [i.value for i in items] == ["b.com"]
