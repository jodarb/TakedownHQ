# Tareas Celery del proyecto. Para acceder a la BD desde una tarea, crear un engine con
# NullPool dentro de asyncio.run() (ver workers/tool_runner.py).
import ast
import asyncio
import shutil
import uuid
from datetime import UTC, datetime
from pathlib import Path

from celery.signals import worker_ready

from app.core.config import settings
from app.workers import tool_runner, variant_runner
from app.workers.celery_app import celery_app

# Tope de duración de una ejecución: si se supera, Celery mata el proceso y la ejecución la cierra
# `tools.reap_orphaned`. Holgado: «web» con 500 hosts puede rondar las 10 h.
RUN_TIME_LIMIT = 12 * 3600


@celery_app.task(name="tools.run", time_limit=RUN_TIME_LIMIT)
def run_tool(run_id: str) -> None:
    asyncio.run(tool_runner.execute(uuid.UUID(run_id)))


@celery_app.task(name="tools.schedule_due")
def schedule_due() -> int:
    return asyncio.run(tool_runner.schedule_due())


def _active_run_ids() -> set[uuid.UUID] | None:
    """Ejecuciones que algún worker está procesando ahora, o None si ningún worker respondió (sin
    esa información no se puede saber cuáles están huérfanas)."""
    replies = celery_app.control.inspect(timeout=5).active()
    if not replies:
        return None
    ids: set[uuid.UUID] = set()
    for tasks in replies.values():
        for task in tasks:
            if task.get("name") != "tools.run":
                continue
            args = task.get("args") or []
            if isinstance(args, str):
                args = ast.literal_eval(args)
            try:
                ids.add(uuid.UUID(str(args[0])))
            except (IndexError, ValueError):
                continue
    return ids


@celery_app.task(name="tools.reap_orphaned")
def reap_orphaned() -> int:
    # Antes de preguntar a los workers: lo que empiece después no se toca.
    checked_at = datetime.now(UTC)
    return asyncio.run(tool_runner.reap_orphaned(_active_run_ids(), checked_at))


@celery_app.task(name="assets.purge_captures")
def purge_captures(asset_ids: list[str]) -> int:
    """Borra del disco las capturas de activos eliminados (el backend las monta en solo lectura)."""
    root = Path(settings.captures_dir).resolve()
    removed = 0
    for raw in asset_ids:
        try:
            folder = root / str(uuid.UUID(raw))
        except ValueError:
            continue
        if folder.is_dir():
            shutil.rmtree(folder, ignore_errors=True)
            removed += 1
    return removed


@celery_app.task(name="lifecycle.evaluate_due")
def lifecycle_evaluate_due() -> int:
    return asyncio.run(tool_runner.lifecycle_evaluate_due())


@celery_app.task(name="lifecycle.refresh")
def lifecycle_refresh() -> int:
    return asyncio.run(tool_runner.lifecycle_refresh())


@celery_app.task(name="audit.purge_access_log")
def purge_access_log() -> int:
    return asyncio.run(tool_runner.purge_access_log())


@worker_ready.connect
def _reap_on_start(sender, **_kwargs) -> None:
    """Al arrancar un worker se cierra lo que dejó a medias el anterior (p. ej. tras
    `docker compose restart worker`), sin esperar a la siguiente pasada periódica."""
    sender.app.send_task("tools.reap_orphaned")


@celery_app.task(name="variants.scan", time_limit=3 * 3600)
def scan_variants(scan_id: str) -> None:
    """Comprobación de los dominios parecidos de un cliente (ver workers/variant_runner.py)."""
    asyncio.run(variant_runner.execute(uuid.UUID(scan_id)))
