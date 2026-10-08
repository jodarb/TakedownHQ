# Tareas Celery del proyecto. Para acceder a la BD desde una tarea, crear un engine con
# NullPool dentro de asyncio.run() (ver workers/tool_runner.py).
import asyncio
import uuid

from app.workers import tool_runner
from app.workers.celery_app import celery_app


@celery_app.task(name="tools.run")
def run_tool(run_id: str) -> None:
    asyncio.run(tool_runner.execute(uuid.UUID(run_id)))


@celery_app.task(name="tools.schedule_due")
def schedule_due() -> int:
    return asyncio.run(tool_runner.schedule_due())
