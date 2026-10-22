"""Periódicas por activo y herramienta (schedule_service y su uso en tool_service): los
disparadores en modo periódico las arrancan (el más reciente sustituye al anterior), el ajuste del
activo tiene prioridad, el planificador lanza las vencidas, la medida de 30 días sin cambio de
estado las apaga y el siguiente cambio las reanuda."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.models.asset import Asset, AssetStatus, AssetType
from app.models.schedule import AssetToolSchedule, ScheduleSource, ScheduleStop
from app.models.tool import ToolRun, ToolRunStatus, ToolTrigger
from app.schemas.bulk import BulkPeriodic
from app.services import bulk_service, schedule_service, tool_service

NOW = datetime.now(UTC)


@pytest.fixture(autouse=True)
def no_queue(monkeypatch):
    monkeypatch.setattr(tool_service.celery_app, "send_task", lambda *a, **kw: None)


@pytest.fixture
async def asset(db):
    asset = Asset(type=AssetType.DOMAIN, value=f"{uuid.uuid4().hex[:8]}.com")
    db.add(asset)
    await db.commit()
    return asset


async def configure(db, key: str, **fields):
    config = (await tool_service.get_configs(db))[key]
    for field, value in fields.items():
        setattr(config, field, value)
    await db.commit()


async def schedule(db, asset, key="whois") -> AssetToolSchedule | None:
    return await schedule_service.get(db, asset.id, key)


async def pending_runs(db, asset, key="whois") -> int:
    rows = await db.execute(
        select(ToolRun).where(
            ToolRun.asset_id == asset.id,
            ToolRun.tool_key == key,
            ToolRun.status == ToolRunStatus.PENDING,
        )
    )
    return len(rows.scalars().all())


# --- Disparadores --------------------------------------------------------------------------


async def test_disparador_una_vez_no_arranca_periodica(db, asset):
    await configure(db, "whois", trigger_on_create=True, create_interval_hours=None)
    await tool_service.dispatch(db, asset, ToolTrigger.ON_CREATE)
    assert await pending_runs(db, asset) == 1
    assert await schedule(db, asset) is None


async def test_disparador_periodico_ejecuta_y_arranca_periodica(db, asset):
    await configure(db, "whois", trigger_on_create=True, create_interval_hours=24)
    await tool_service.dispatch(db, asset, ToolTrigger.ON_CREATE)
    assert await pending_runs(db, asset) == 1
    row = await schedule(db, asset)
    assert row.source == ScheduleSource.TRIGGER
    assert row.trigger == "create"
    assert row.interval_hours == 24
    assert timedelta(hours=23) < row.next_run_at - datetime.now(UTC) <= timedelta(hours=24)


async def test_el_disparador_mas_reciente_sustituye_al_anterior(db, asset):
    await configure(
        db,
        "whois",
        trigger_on_create=True,
        create_interval_hours=24,
        trigger_statuses=["requested"],
        status_intervals={"requested": 6},
    )
    await tool_service.dispatch(db, asset, ToolTrigger.ON_CREATE)
    await tool_service.dispatch(db, asset, ToolTrigger.ON_STATUS_CHANGE, AssetStatus.REQUESTED)
    row = await schedule(db, asset)
    assert (row.trigger, row.interval_hours) == ("requested", 6)


async def test_el_ajuste_del_activo_tiene_prioridad(db, asset):
    await configure(db, "whois", trigger_on_create=True, create_interval_hours=24)
    await schedule_service.set_on_asset(db, asset.id, "whois", 12, False)
    await tool_service.dispatch(db, asset, ToolTrigger.ON_CREATE)
    row = await schedule(db, asset)
    assert (row.source, row.interval_hours) == (ScheduleSource.ASSET, 12)
    assert await pending_runs(db, asset) == 1  # La ejecución puntual del disparador sí se lanza.


async def test_desactivada_en_el_activo_y_volver_a_la_configuracion_general(db, asset):
    await configure(db, "whois", trigger_on_create=True, create_interval_hours=24)
    await schedule_service.set_on_asset(db, asset.id, "whois", None, False)
    await tool_service.dispatch(db, asset, ToolTrigger.ON_CREATE)
    row = await schedule(db, asset)
    assert row.source == ScheduleSource.ASSET and not row.active
    await schedule_service.inherit(db, asset.id, "whois")
    await tool_service.dispatch(db, asset, ToolTrigger.ON_CREATE)
    assert (await schedule(db, asset)).source == ScheduleSource.TRIGGER


async def test_sin_permiso_no_arranca_lo_que_toca_al_objetivo(db, asset):
    await configure(db, "liveness", trigger_on_create=True, create_interval_hours=6)
    await tool_service.dispatch(db, asset, ToolTrigger.ON_CREATE)
    assert await schedule(db, asset, "liveness") is None
    await tool_service.dispatch(db, asset, ToolTrigger.ON_CREATE, allow_direct=True)
    row = await schedule(db, asset, "liveness")
    assert row.allow_direct  # El permiso de la acción queda en la periódica.


# --- Planificador --------------------------------------------------------------------------


async def due_row(db, asset, key="whois", **fields) -> AssetToolSchedule:
    values = {
        "source": ScheduleSource.ASSET,
        "interval_hours": 6,
        "next_run_at": NOW - timedelta(minutes=1),
        "started_at": NOW,
        **fields,
    }
    row = AssetToolSchedule(asset_id=asset.id, tool_key=key, **values)
    db.add(row)
    await db.commit()
    return row


async def test_lanza_las_vencidas_y_programa_la_siguiente(db, asset):
    await due_row(db, asset)
    assert await tool_service.schedule_due(db) == 1
    row = await schedule(db, asset)
    assert row.next_run_at > datetime.now(UTC) + timedelta(hours=5)
    # Ya tiene una ejecución en cola: no se duplica aunque vuelva a vencer.
    row.next_run_at = NOW - timedelta(minutes=1)
    await db.commit()
    assert await tool_service.schedule_due(db) == 0


async def test_no_lanza_en_descartados_ni_sin_permiso(db, asset):
    await due_row(db, asset, "liveness")
    assert await tool_service.schedule_due(db) == 0  # Saldría por la IP del servidor sin permiso.
    row = await schedule(db, asset, "liveness")
    row.allow_direct = True
    await db.commit()
    asset.status = AssetStatus.DISCARDED
    await db.commit()
    assert await tool_service.schedule_due(db) == 0
    asset.status = AssetStatus.DETECTED
    row.next_run_at = NOW - timedelta(minutes=1)  # La pasada sin permiso la aplazó.
    await db.commit()
    assert await tool_service.schedule_due(db) == 1


async def test_las_que_no_se_lanzan_no_ocupan_el_lote(db, asset, monkeypatch):
    # Una periódica en pausa (sin permiso) vencida antes que otra que sí se puede lanzar.
    monkeypatch.setattr(tool_service, "SCHEDULE_BATCH", 1)
    paused = await due_row(db, asset, "liveness", next_run_at=NOW - timedelta(hours=2))
    await due_row(db, asset, "whois")
    assert await tool_service.schedule_due(db) == 0
    # Se aplaza como mucho SCHEDULE_RETRY (no un intervalo entero) y deja sitio a la otra.
    await db.refresh(paused)
    assert paused.next_run_at <= datetime.now(UTC) + tool_service.SCHEDULE_RETRY
    assert paused.next_run_at > datetime.now(UTC)
    assert await tool_service.schedule_due(db) == 1


# --- Apagado -------------------------------------------------------------------------------


async def test_30_dias_sin_cambio_de_estado_la_apagan_y_un_cambio_la_reanuda(db, asset):
    old = NOW - timedelta(days=31)
    asset.status_changed_at = old
    await db.commit()
    await due_row(db, asset, started_at=old)
    assert await tool_service.schedule_due(db) == 0
    row = await schedule(db, asset)
    assert row.stopped_reason == ScheduleStop.INACTIVITY
    await tool_service.dispatch(db, asset, ToolTrigger.ON_STATUS_CHANGE, AssetStatus.CONFIRMED)
    row = await schedule(db, asset)
    assert row.active


async def test_quitar_y_reactivar_periodicas_en_masa(db, asset):
    await due_row(db, asset)
    db.add(ToolRun(tool_key="whois", asset_id=asset.id, trigger=ToolTrigger.SCHEDULED))
    await db.commit()
    result = await bulk_service.set_periodic(db, BulkPeriodic(ids=[asset.id], enabled=False))
    assert (result.applied, result.cancelled_runs) == (1, 1)
    assert (await schedule(db, asset)).stopped_reason == ScheduleStop.MANUAL
    result = await bulk_service.set_periodic(db, BulkPeriodic(ids=[asset.id], enabled=True))
    assert result.applied == 1
    assert (await schedule(db, asset)).active


async def test_reanudar_una_herramienta(db, asset):
    await due_row(db, asset)
    await due_row(db, asset, "dns")
    await schedule_service.stop(db, [asset.id], ScheduleStop.MANUAL)
    await db.commit()
    assert await schedule_service.resume(db, [asset.id], tool_key="dns") == 1
    await db.commit()
    assert (await schedule(db, asset, "dns")).active
    assert not (await schedule(db, asset, "whois")).active
