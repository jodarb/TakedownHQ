"""Auditoría (`Perm.AUDIT_READ`: admins y masters): los registros de actividad, administración y
usuarios (`/audit?category=`) y el de acceso (`/audit/access`, también exportable en formato de
Apache). Ver core/audit.py."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require
from app.core.database import get_db
from app.core.permissions import Perm
from app.models.audit import AuditCategory
from app.schemas.audit import AccessLogPage, AccessLogRead, AuditEventRead, AuditPage
from app.services import audit_service

router = APIRouter(dependencies=[Depends(require(Perm.AUDIT_READ))])


@router.get("", response_model=AuditPage)
async def list_audit(
    category: AuditCategory | None = None,
    user_id: uuid.UUID | None = None,
    action: str | None = Query(default=None, max_length=64),
    ip: str | None = Query(default=None, max_length=45),
    q: str | None = Query(default=None, max_length=200),
    since: datetime | None = None,
    until: datetime | None = None,
    failed: bool | None = None,
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> AuditPage:
    """Registro de auditoría (`category`: activity, admin o users), de lo más reciente a lo más
    antiguo. `ip` filtra por prefijo; `q` busca en el usuario y la ruta."""
    total, items = await audit_service.list_events(
        db,
        category=category,
        user_id=user_id,
        action=action,
        ip=ip.strip() if ip else None,
        q=q.strip() if q else None,
        since=since,
        until=until,
        failed=failed,
        limit=limit,
        offset=offset,
    )
    return AuditPage(total=total, items=[AuditEventRead.model_validate(e) for e in items])


@router.get("/actions", response_model=list[str])
async def list_audit_actions(
    category: AuditCategory, db: AsyncSession = Depends(get_db)
) -> list[str]:
    """Acciones que aparecen en un registro, para filtrar por ellas."""
    return await audit_service.actions(db, category)


def _access_filters(
    user_id: uuid.UUID | None = None,
    anonymous: bool | None = None,
    ip: str | None = Query(default=None, max_length=45),
    method: str | None = Query(default=None, max_length=10),
    status: str | None = Query(default=None, max_length=3, pattern=r"^([1-5]xx|\d{3})$"),
    q: str | None = Query(default=None, max_length=200),
    since: datetime | None = None,
    until: datetime | None = None,
) -> dict:
    return {
        "user_id": user_id,
        "anonymous": anonymous,
        "ip": ip.strip() if ip else None,
        "method": method,
        "status": status,
        "q": q.strip() if q else None,
        "since": since,
        "until": until,
    }


@router.get("/access", response_model=AccessLogPage)
async def list_access_log(
    filters: dict = Depends(_access_filters),
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> AccessLogPage:
    """Registro de acceso (cada petición a la API), de lo más reciente a lo más antiguo. `status`
    es un código («404») o una clase («4xx»); `anonymous`, sin sesión (true) o con ella (false)."""
    total, items = await audit_service.list_access(db, limit=limit, offset=offset, **filters)
    return AccessLogPage(
        total=total,
        items=[
            AccessLogRead.model_validate(
                {**{c: getattr(e, c) for c in AccessLogRead.model_fields if c != "line"},
                 "line": audit_service.apache_line(e)}
            )
            for e in items
        ],
    )


@router.get("/access/export")
async def export_access_log(
    filters: dict = Depends(_access_filters), db: AsyncSession = Depends(get_db)
) -> StreamingResponse:
    """Las entradas filtradas en formato de Apache (*combined* + duración en ms), en orden
    cronológico; como mucho las 100.000 más recientes."""
    lines = await audit_service.export_access(db, **filters)
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    return StreamingResponse(
        iter(lines),
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="access-{stamp}.log"'},
    )
