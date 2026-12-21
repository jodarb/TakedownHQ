from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "worker",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    # Celery Beat (servicio `beat` en docker-compose): planificador de herramientas periódicas.
    beat_schedule={
        "tools-schedule-due": {"task": "tools.schedule_due", "schedule": 300.0},
        # Cierra las ejecuciones que quedaron «en curso» o «pendientes» sin worker que las procese.
        # Reglas del ciclo de vida con tiempo en el estado (lifecycle_service.evaluate_due).
        "lifecycle-evaluate-due": {"task": "lifecycle.evaluate_due", "schedule": 900.0},
        "tools-reap-orphaned": {"task": "tools.reap_orphaned", "schedule": 600.0},
        # Borra lo que tenga más días que `AppSettings.access_log_days` del registro de acceso.
        "audit-purge-access-log": {"task": "audit.purge_access_log", "schedule": 86400.0},
    },
)
