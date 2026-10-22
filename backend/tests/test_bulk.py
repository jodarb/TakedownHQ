"""Acciones en masa sobre activos (bulk_service) y ordenación de la lista (asset_service)."""

import io
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import UploadFile
from sqlalchemy import func, select

from app.models.asset import Asset, AssetNature, AssetStatus, AssetType
from app.models.asset_status_change import AssetStatusChange
from app.models.client import Client
from app.models.evidence import Evidence
from app.models.ioc import Ioc, IocSighting
from app.schemas.bulk import BulkPatch, BulkStatus
from app.services import asset_service, bulk_service, evidence_service, tool_service


@pytest.fixture(autouse=True)
def no_queue(monkeypatch):
    """Ni ejecuciones de herramientas ni borrado de capturas llegan a Celery."""
    sent: list[tuple[str, list]] = []

    def send_task(name, args=None, **_kw):
        sent.append((name, args))

    monkeypatch.setattr(tool_service.celery_app, "send_task", send_task)
    return sent


@pytest.fixture
def evidence_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(evidence_service, "evidence_root", lambda: tmp_path)
    return tmp_path


async def add(db, value: str, **fields) -> Asset:
    asset = Asset(type=AssetType.DOMAIN, value=value, **fields)
    db.add(asset)
    await db.commit()
    return asset


# --- Ordenación ----------------------------------------------------------------------------


async def test_ordena_por_columna_con_vacios_al_final(db):
    now = datetime.now(UTC)
    await add(db, "b.com", detected_at=now - timedelta(days=1))
    await add(db, "a.com")
    await add(db, "c.com", detected_at=now - timedelta(days=5))
    values = lambda items: [a.value for a in items]  # noqa: E731
    _, items = await asset_service.list_assets(db, sort="value", order="asc")
    assert values(items) == ["a.com", "b.com", "c.com"]
    _, items = await asset_service.list_assets(db, sort="detected_at", order="asc")
    assert values(items) == ["c.com", "b.com", "a.com"]
    _, items = await asset_service.list_assets(db, sort="detected_at", order="desc")
    assert values(items) == ["b.com", "c.com", "a.com"]


async def test_ordena_por_cliente(db):
    zeta, alfa = Client(name="Zeta"), Client(name="Alfa")
    db.add_all([zeta, alfa])
    await db.commit()
    await add(db, "z.com", client_id=zeta.id)
    await add(db, "sin.com")
    await add(db, "a.com", client_id=alfa.id)
    _, items = await asset_service.list_assets(db, sort="client", order="asc")
    assert [a.value for a in items] == ["a.com", "z.com", "sin.com"]


async def test_ordena_por_estado_de_vida(db):
    await add(db, "nunca.com")
    await add(db, "fuera.com", liveness_state="offline")
    await add(db, "duda.com", liveness_state="unknown")
    await add(db, "vivo.com", liveness_state="online")
    values = lambda items: [a.value for a in items]  # noqa: E731
    _, items = await asset_service.list_assets(db, sort="liveness", order="asc")
    assert values(items) == ["vivo.com", "fuera.com", "duda.com", "nunca.com"]
    _, items = await asset_service.list_assets(db, sort="liveness", order="desc")
    assert values(items) == ["duda.com", "fuera.com", "vivo.com", "nunca.com"]


# --- Cambios -------------------------------------------------------------------------------


async def test_estado_en_masa_omite_los_que_ya_estaban(db):
    a = await add(db, "a.com")
    b = await add(db, "b.com", status=AssetStatus.CONFIRMED)
    missing = uuid.uuid4()
    result = await bulk_service.change_status(
        db, BulkStatus(ids=[a.id, b.id, missing], status=AssetStatus.CONFIRMED, note="lote"), False
    )
    assert result.applied == 1
    assert [s.value for s in result.skipped] == ["b.com"]
    assert result.missing == [missing]
    change = await db.scalar(select(AssetStatusChange).where(AssetStatusChange.asset_id == a.id))
    assert change.note == "lote"


async def test_estado_en_masa_sigue_si_uno_falla(db, monkeypatch):
    a = await add(db, "a.com")
    b = await add(db, "b.com")
    c = await add(db, "c.com")
    ids = [a.id, b.id, c.id]  # El rollback de un fallo expira los objetos.
    real = asset_service.change_status

    async def flaky(db, asset, *args, **kwargs):
        if asset.value == "a.com":
            raise RuntimeError("fallo de BD")
        await real(db, asset, *args, **kwargs)
        if asset.value == "b.com":
            raise RuntimeError("Redis caído")  # Tras guardar el estado, al lanzar herramientas.

    monkeypatch.setattr(asset_service, "change_status", flaky)
    result = await bulk_service.change_status(
        db, BulkStatus(ids=ids, status=AssetStatus.CONFIRMED), False
    )
    assert result.applied == 2  # b (guardado aunque fallaran sus herramientas) y c.
    failed = {f.value: f.detail for f in result.failed}
    assert failed["a.com"].startswith("Error inesperado")
    assert "herramientas" in failed["b.com"]
    rows = await db.execute(
        select(Asset.value, Asset.status).where(Asset.id.in_(ids))
    )
    statuses = dict(rows.tuples().all())
    assert statuses == {
        "a.com": AssetStatus.DETECTED,
        "b.com": AssetStatus.CONFIRMED,
        "c.com": AssetStatus.CONFIRMED,
    }


async def test_cliente_naturaleza_y_nota_en_masa(db):
    client = Client(name="Acme")
    db.add(client)
    await db.commit()
    a = await add(db, "a.com", notes="previa")
    b = await add(db, "b.com")
    result = await bulk_service.patch(
        db,
        BulkPatch(
            ids=[a.id, b.id],
            client_id=client.id,
            nature=AssetNature.MALICIOUS_REGISTRATION,
            note="Denunciado en lote",
        ),
    )
    assert result.applied == 2
    for asset in (a, b):
        await db.refresh(asset)
        assert asset.client_id == client.id
        assert asset.nature == AssetNature.MALICIOUS_REGISTRATION
        assert asset.notes.endswith("Denunciado en lote")
    assert a.notes.startswith("previa\n\n[")


async def test_asignar_cliente_que_ya_tiene_el_mismo_activo_falla_solo_ese(db):
    client = Client(name="Acme")
    db.add(client)
    await db.commit()
    await add(db, "a.com", client_id=client.id)
    dup = await add(db, "a.com")
    other = await add(db, "b.com")
    result = await bulk_service.patch(db, BulkPatch(ids=[dup.id, other.id], client_id=client.id))
    assert result.applied == 1
    assert [f.value for f in result.failed] == ["a.com"]


def test_patch_sin_cambios_no_es_valido():
    with pytest.raises(ValueError):
        BulkPatch(ids=[uuid.uuid4()])


async def test_evidencia_en_masa(db, evidence_dir):
    a = await add(db, "a.com")
    b = await add(db, "b.com")
    upload = UploadFile(io.BytesIO(b"captura"), filename="phish.png")
    result = await bulk_service.add_evidence(db, [a.id, b.id], upload, "Captura común", None)
    assert result.applied == 2
    rows = (await db.execute(select(Evidence))).scalars().all()
    assert {r.asset_id for r in rows} == {a.id, b.id}
    assert all(r.size == 7 for r in rows)
    assert all((evidence_dir / r.storage_path).read_bytes() == b"captura" for r in rows)


# --- Eliminación ---------------------------------------------------------------------------


async def test_eliminar_borra_en_cascada_y_los_iocs_huerfanos(db, evidence_dir, no_queue):
    a = await add(db, "a.com")
    b = await add(db, "b.com")
    solo_a = Ioc(type="ip", value="203.0.113.1")
    comun = Ioc(type="ip", value="203.0.113.2")
    db.add_all([solo_a, comun])
    await db.flush()
    db.add_all(
        [
            IocSighting(ioc_id=solo_a.id, asset_id=a.id, source="manual"),
            IocSighting(ioc_id=comun.id, asset_id=a.id, source="manual"),
            IocSighting(ioc_id=comun.id, asset_id=b.id, source="manual"),
        ]
    )
    await db.commit()
    (evidence_dir / str(a.id)).mkdir()
    (evidence_dir / str(a.id) / "f").write_bytes(b"x")

    result = await bulk_service.delete_assets(db, [a.id])
    assert result.applied == 1
    assert await db.get(Asset, b.id) is not None
    assert await db.scalar(select(func.count()).select_from(Asset).where(Asset.id == a.id)) == 0
    iocs = {i.value for i in (await db.execute(select(Ioc))).scalars()}
    assert iocs == {"203.0.113.2"}  # El que solo estaba en «a» se borra; el común se queda.
    assert not (evidence_dir / str(a.id)).exists()
    assert ("assets.purge_captures", [[str(a.id)]]) in no_queue
