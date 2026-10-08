import uuid

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.timeline_event import TimelineEvent
from app.schemas.timeline import EventSource


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


async def list_events(
    db: AsyncSession,
    job_id: uuid.UUID,
    *,
    q: str | None,
    source: EventSource | None,
    limit: int,
    offset: int,
) -> tuple[int, list[TimelineEvent]]:
    conditions: list[ColumnElement[bool]] = [TimelineEvent.job_id == job_id]
    if source is not None:
        conditions.append(TimelineEvent.source == source)
    if q:
        pattern = f"%{_escape_like(q)}%"
        conditions.append(
            or_(
                TimelineEvent.artifact.ilike(pattern, escape="\\"),
                TimelineEvent.action.ilike(pattern, escape="\\"),
                TimelineEvent.sha256.ilike(pattern, escape="\\"),
            )
        )

    total = await db.scalar(select(func.count()).select_from(TimelineEvent).where(*conditions))
    result = await db.execute(
        select(TimelineEvent)
        .where(*conditions)
        .order_by(TimelineEvent.timestamp, TimelineEvent.id)
        .offset(offset)
        .limit(limit)
    )
    return total or 0, list(result.scalars().all())
