import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.job import Job
from app.schemas.job import JobCreate, JobRead
from app.schemas.timeline import EventSource, TimelineEventPage, TimelineEventRead
from app.services import job_service, timeline_service
from app.workers.tasks import run_example_job

router = APIRouter()


async def _get_job_or_404(job_id: uuid.UUID, db: AsyncSession) -> Job:
    job = await job_service.get_job(db, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    return job


@router.post("", response_model=JobRead, status_code=status.HTTP_202_ACCEPTED)
async def create_job(data: JobCreate, db: AsyncSession = Depends(get_db)) -> JobRead:
    job = await job_service.create_job(db, data)
    run_example_job.delay(str(job.id))
    return JobRead.model_validate(job)


@router.get("", response_model=list[JobRead])
async def list_jobs(db: AsyncSession = Depends(get_db)) -> list[JobRead]:
    jobs = await job_service.list_jobs(db)
    return [JobRead.model_validate(j) for j in jobs]


@router.get("/{job_id}", response_model=JobRead)
async def get_job(job_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> JobRead:
    return JobRead.model_validate(await _get_job_or_404(job_id, db))


@router.delete("/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_job(job_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> Response:
    await job_service.delete_job(db, await _get_job_or_404(job_id, db))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{job_id}/events", response_model=TimelineEventPage)
async def list_job_events(
    job_id: uuid.UUID,
    q: str | None = Query(default=None, max_length=200),
    source: EventSource | None = None,
    limit: int = Query(default=500, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> TimelineEventPage:
    await _get_job_or_404(job_id, db)
    total, events = await timeline_service.list_events(
        db, job_id, q=q, source=source, limit=limit, offset=offset
    )
    return TimelineEventPage(total=total, items=[TimelineEventRead.model_validate(e) for e in events])
