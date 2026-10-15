"""Permiso expreso para salir por la IP del servidor: las herramientas que tocan al objetivo sin
VPS no se lanzan solas (alta, cambio de estado, periódicas) sin el permiso de la herramienta
(`ToolConfig.allow_direct`) o el del usuario para esa acción (`allow_direct`)."""

import uuid

import pytest

from app.models.asset import Asset, AssetStatus, AssetType
from app.models.tool import ToolTrigger
from app.services import tool_service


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
