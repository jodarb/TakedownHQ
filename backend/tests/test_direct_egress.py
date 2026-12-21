"""Permiso expreso para salir por la IP del servidor: las herramientas que tocan al objetivo sin
VPS no se lanzan solas (alta, cambio de estado, periódicas) sin el permiso de la herramienta
(`ToolConfig.allow_direct`) o el del usuario para esa acción (`allow_direct`)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.models.asset import Asset, AssetStatus, AssetType
from app.models.schedule import AssetToolSchedule, ScheduleSource
from app.models.tool import ToolTrigger
from app.schemas.app_settings import AppSettingsUpdate
from app.services import settings_service, tool_service


@pytest.fixture(autouse=True)
def no_queue(monkeypatch):
    """Que las ejecuciones creadas no lleguen a la cola de Celery."""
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


async def dispatched(db, asset, **kw) -> set[str]:
    runs = await tool_service.dispatch(db, asset, ToolTrigger.ON_CREATE, **kw)
    return {r.tool_key for r in runs}


async def test_sin_permiso_no_se_lanza_lo_que_toca_al_objetivo(db, asset):
    keys = await dispatched(db, asset)
    assert "liveness" not in keys
    assert "whois" in keys  # Lo que no toca al objetivo se lanza siempre.


async def test_permiso_del_usuario_para_esta_accion(db, asset):
    assert "liveness" in await dispatched(db, asset, allow_direct=True)


async def test_permiso_de_la_herramienta(db, asset):
    await configure(db, "liveness", allow_direct=True)
    assert "liveness" in await dispatched(db, asset)


async def test_si_sale_por_el_vps_no_necesita_permiso(db, asset):
    # Si el VPS cae, la ejecución falla en el worker: nunca sale por la IP del servidor.
    await configure(db, "liveness", use_vps=True)
    assert "liveness" in await dispatched(db, asset)


async def test_cambio_de_estado(db, asset):
    await configure(db, "liveness", trigger_statuses=[AssetStatus.REQUESTED.value])
    runs = await tool_service.dispatch(
        db, asset, ToolTrigger.ON_STATUS_CHANGE, AssetStatus.REQUESTED
    )
    assert "liveness" not in {r.tool_key for r in runs}
    runs = await tool_service.dispatch(
        db, asset, ToolTrigger.ON_STATUS_CHANGE, AssetStatus.REQUESTED, allow_direct=True
    )
    assert "liveness" in {r.tool_key for r in runs}


async def block_direct_egress(db) -> None:
    """Configuración general: salida por la IP del servidor desactivada."""
    current = AppSettingsUpdate.model_validate(await settings_service.get(db), from_attributes=True)
    await settings_service.update(db, current.model_copy(update={"allow_direct_egress": False}))


async def test_bloqueo_general_ignora_los_permisos(db, asset):
    await block_direct_egress(db)
    await configure(db, "liveness", allow_direct=True)
    keys = await dispatched(db, asset, allow_direct=True)
    assert "liveness" not in keys
    assert "whois" in keys


async def test_bloqueo_general_no_afecta_al_vps(db, asset):
    await block_direct_egress(db)
    await configure(db, "liveness", use_vps=True)
    assert "liveness" in await dispatched(db, asset)


async def test_bloqueo_general_rechaza_la_ejecucion_manual(db, asset):
    await block_direct_egress(db)
    with pytest.raises(tool_service.DirectEgressBlockedError):
        await tool_service.run_manually(db, asset, "liveness")
    # Lo que no toca al objetivo, o sale por el VPS, se sigue lanzando.
    assert (await tool_service.run_manually(db, asset, "whois")).tool_key == "whois"
    await configure(db, "liveness", use_vps=True)
    assert (await tool_service.run_manually(db, asset, "liveness")).tool_key == "liveness"


async def test_bloqueo_general_frena_las_periodicas(db, asset):
    now = datetime.now(UTC)
    db.add(
        AssetToolSchedule(
            asset_id=asset.id,
            tool_key="liveness",
            source=ScheduleSource.ASSET,
            interval_hours=6,
            allow_direct=True,
            next_run_at=now - timedelta(minutes=1),
            started_at=now,
        )
    )
    await db.commit()
    await block_direct_egress(db)
    assert await tool_service.schedule_due(db) == 0
