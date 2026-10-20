import uuid
from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditEvent


async def list_events(
    db: AsyncSession,
    *,
    user_id: uuid.UUID | None = None,
    action: str | None = None,
    q: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    failed: bool | None = None,
    limit: int = 200,
    offset: int = 0,
) -> tuple[int, list[AuditEvent]]:
    """Entradas de auditoría, de la más reciente a la más antigua, y su total. `q` busca en el
    usuario y la ruta; `failed` filtra por respuestas de error (código ≥ 400) o correctas."""
    conditions = []
    if user_id is not None:
        conditions.append(AuditEvent.user_id == user_id)
    if action:
        conditions.append(AuditEvent.action == action)
    if q:
        like = f"%{q}%"
        conditions.append(or_(AuditEvent.username.ilike(like), AuditEvent.path.ilike(like)))
    if since is not None:
        conditions.append(AuditEvent.at >= since)
    if until is not None:
        conditions.append(AuditEvent.at < until)
    if failed is not None:
        conditions.append(AuditEvent.status_code >= 400 if failed else AuditEvent.status_code < 400)
    total = await db.scalar(select(func.count()).select_from(AuditEvent).where(*conditions)) or 0
    result = await db.execute(
        select(AuditEvent)
        .where(*conditions)
        .order_by(AuditEvent.at.desc(), AuditEvent.id)
        .limit(limit)
        .offset(offset)
    )
    return total, list(result.scalars().all())
