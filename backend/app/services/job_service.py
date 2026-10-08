import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.job import Job
from app.schemas.job import JobCreate


async def create_job(db: AsyncSession, data: JobCreate) -> Job:
    job = Job(name=data.name)
    db.add(job)
    await db.commit()
    await db.refresh(job)
    return job


async def get_job(db: AsyncSession, job_id: uuid.UUID) -> Job | None:
    return await db.get(Job, job_id)


async def list_jobs(db: AsyncSession, limit: int = 50) -> list[Job]:
    result = await db.execute(select(Job).order_by(Job.created_at.desc()).limit(limit))
    return list(result.scalars().all())


async def delete_job(db: AsyncSession, job: Job) -> None:
    # Los eventos asociados se eliminan por ON DELETE CASCADE.
    await db.delete(job)
    await db.commit()
