import asyncio
import itertools
import uuid

from sqlalchemy import insert, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.models.job import Job, JobStatus
from app.models.timeline_event import TimelineEvent
from app.services.sample_data import generate_timeline
from app.workers.celery_app import celery_app

SAMPLE_EVENT_COUNT = 25_000
INSERT_BATCH_SIZE = 5_000


async def _ingest_sample_timeline(job_id: uuid.UUID) -> None:
    # Engine propio con NullPool: cada asyncio.run() crea un event loop nuevo
    # y las conexiones de asyncpg no pueden reutilizarse entre loops.
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with session_factory() as session:
            job = await session.get(Job, job_id)
            if job is None:
                return
            job.status = JobStatus.RUNNING
            await session.commit()

            try:
                count = 0
                for batch in itertools.batched(generate_timeline(job_id, SAMPLE_EVENT_COUNT), INSERT_BATCH_SIZE):
                    await session.execute(insert(TimelineEvent), [{**e, "job_id": job_id} for e in batch])
                    count += len(batch)
                job.status = JobStatus.SUCCESS
                job.event_count = count
                job.result = f"{count} eventos sintéticos ingeridos"
                await session.commit()
            except Exception as exc:
                await session.rollback()
                await session.execute(
                    update(Job).where(Job.id == job_id).values(status=JobStatus.FAILED, result=str(exc))
                )
                await session.commit()
                raise
    finally:
        await engine.dispose()


@celery_app.task(name="jobs.run_example")
def run_example_job(job_id: str) -> None:
    """Tarea de ejemplo: simula la ingesta de un timeline forense (MFT, EVTX, Prefetch, Registro)."""
    asyncio.run(_ingest_sample_timeline(uuid.UUID(job_id)))
