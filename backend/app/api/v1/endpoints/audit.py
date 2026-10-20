import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require
from app.core.database import get_db
from app.core.permissions import Perm
from app.schemas.audit import AuditEventRead, AuditPage
from app.services import audit_service

router = APIRouter(dependencies=[Depends(require(Perm.AUDIT_READ))])


@router.get("", response_model=AuditPage)
async def list_audit(
    user_id: uuid.UUID | None = None,
    action: str | None = Query(default=None, max_length=64),
    q: str | None = Query(default=None, max_length=200),
    since: datetime | None = None,
    until: datetime | None = None,
    failed: bool | None = None,
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> AuditPage:
    """Registro de auditoría, de lo más reciente a lo más antiguo."""
    total, items = await audit_service.list_events(
        db,
        user_id=user_id,
        action=action,
        q=q.strip() if q else None,
        since=since,
        until=until,
        failed=failed,
        limit=limit,
        offset=offset,
    )
    return AuditPage(total=total, items=[AuditEventRead.model_validate(e) for e in items])
