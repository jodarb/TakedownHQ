# Tareas Celery del proyecto. Ejemplo:
#
#   @celery_app.task(name="evidence.parse_mft")
#   def parse_mft(evidence_id: str) -> None:
#       asyncio.run(_parse_mft(uuid.UUID(evidence_id)))
#
# Ver workers/celery_app.py. Para acceder a la BD desde una tarea, crear un engine con
# NullPool dentro de asyncio.run() (las conexiones asyncpg no se comparten entre event loops).
from app.workers.celery_app import celery_app  # noqa: F401
