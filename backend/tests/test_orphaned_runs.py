"""Cierre de ejecuciones huérfanas (tool_service.reap_orphaned_runs) y lectura de las ejecuciones
activas de los workers (tasks._active_run_ids). Los primeros usan la BD de pruebas."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.models.asset import Asset, AssetType
from app.models.tool import ToolRun, ToolRunStatus, ToolTrigger
from app.services.tool_service import STALE_PENDING, reap_orphaned_runs
from app.workers import tasks

NOW = datetime.now(UTC)


@pytest.fixture
async def asset(db):
    asset = Asset(type=AssetType.DOMAIN, value=f"{uuid.uuid4().hex[:8]}.com")
    db.add(asset)
    await db.commit()
    return asset


async def add_run(db, asset, status: ToolRunStatus, *, created: timedelta, started=None) -> ToolRun:
    """Ejecución creada hace `created` y, si se indica, empezada hace `started`."""
    run = ToolRun(
        tool_key="whois",
        asset_id=asset.id,
        trigger=ToolTrigger.SCHEDULED,
        status=status,
        created_at=NOW - created,
        started_at=NOW - started if started is not None else None,
    )
    db.add(run)
    await db.commit()
    return run


async def status_of(db, run: ToolRun) -> ToolRunStatus:
    await db.refresh(run)
    return run.status


# --- En curso ------------------------------------------------------------------------------


async def test_en_curso_sin_worker_se_cierra(db, asset):
    run = await add_run(db, asset, ToolRunStatus.RUNNING, created=timedelta(hours=1), started=timedelta(hours=1))
    assert await reap_orphaned_runs(db, set(), NOW) == 1
    assert await status_of(db, run) == ToolRunStatus.FAILED
    assert "worker se detuvo" in run.error
    assert run.finished_at is not None


async def test_en_curso_que_un_worker_esta_ejecutando_no_se_toca(db, asset):
    run = await add_run(db, asset, ToolRunStatus.RUNNING, created=timedelta(hours=1), started=timedelta(hours=1))
    assert await reap_orphaned_runs(db, {run.id}, NOW) == 0
    assert await status_of(db, run) == ToolRunStatus.RUNNING


async def test_en_curso_empezada_despues_de_preguntar_a_los_workers_no_se_toca(db, asset):
    run = await add_run(db, asset, ToolRunStatus.RUNNING, created=timedelta(0), started=timedelta(0))
    checked_at = NOW - timedelta(seconds=5)  # Se preguntó a los workers antes de que empezara.
    assert await reap_orphaned_runs(db, set(), checked_at) == 0
    assert await status_of(db, run) == ToolRunStatus.RUNNING


async def test_si_ningun_worker_responde_no_se_cierran_las_en_curso(db, asset):
    run = await add_run(db, asset, ToolRunStatus.RUNNING, created=timedelta(hours=1), started=timedelta(hours=1))
    assert await reap_orphaned_runs(db, None, NOW) == 0
    assert await status_of(db, run) == ToolRunStatus.RUNNING


# --- Pendientes ----------------------------------------------------------------------------


async def test_pendiente_antigua_se_cierra(db, asset):
    run = await add_run(db, asset, ToolRunStatus.PENDING, created=STALE_PENDING + timedelta(hours=1))
    assert await reap_orphaned_runs(db, None, NOW) == 1
    assert await status_of(db, run) == ToolRunStatus.FAILED
    assert "cola" in run.error


async def test_pendiente_reciente_no_se_toca(db, asset):
    run = await add_run(db, asset, ToolRunStatus.PENDING, created=STALE_PENDING - timedelta(hours=1))
    assert await reap_orphaned_runs(db, set(), NOW) == 0
    assert await status_of(db, run) == ToolRunStatus.PENDING


async def test_terminadas_no_se_tocan(db, asset):
    old = timedelta(days=3)
    ok = await add_run(db, asset, ToolRunStatus.SUCCESS, created=old, started=old)
    ko = await add_run(db, asset, ToolRunStatus.FAILED, created=old, started=old)
    assert await reap_orphaned_runs(db, set(), NOW) == 0
    assert await status_of(db, ok) == ToolRunStatus.SUCCESS
    assert await status_of(db, ko) == ToolRunStatus.FAILED


# --- Ejecuciones activas de los workers ----------------------------------------------------


class FakeInspect:
    def __init__(self, replies):
        self.replies = replies

    def active(self):
        return self.replies


@pytest.fixture
def inspect_replies(monkeypatch):
    replies: dict = {}

    def fake_inspect(timeout):
        return FakeInspect(replies["value"])

    monkeypatch.setattr(tasks.celery_app.control, "inspect", fake_inspect)
    return replies


def test_active_run_ids_lee_los_tools_run_de_todos_los_workers(inspect_replies):
    a, b = uuid.uuid4(), uuid.uuid4()
    inspect_replies["value"] = {
        "worker1@host": [
            {"name": "tools.run", "args": [str(a)]},
            {"name": "tools.reap_orphaned", "args": []},
        ],
        # Algunas versiones de Celery dan los argumentos como texto.
        "worker2@host": [{"name": "tools.run", "args": f"('{b}',)"}],
    }
    assert tasks._active_run_ids() == {a, b}


def test_active_run_ids_ignora_argumentos_no_validos(inspect_replies):
    inspect_replies["value"] = {"w@h": [{"name": "tools.run", "args": []}, {"name": "tools.run", "args": ["x"]}]}
    assert tasks._active_run_ids() == set()


@pytest.mark.parametrize("replies", [None, {}])
def test_active_run_ids_sin_respuesta_de_ningun_worker(inspect_replies, replies):
    inspect_replies["value"] = replies
    assert tasks._active_run_ids() is None
