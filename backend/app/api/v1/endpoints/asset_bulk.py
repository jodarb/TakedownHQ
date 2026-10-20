"""Acciones en masa sobre activos (`/assets/bulk/...`). Se registra antes que `/assets` para que
«bulk» no se interprete como el id de un activo."""

import uuid

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import client_scope, require
from app.core.audit import note as audit_note
from app.core.database import get_db
from app.core.permissions import Perm
from app.core.scope import ClientScope
from app.models.user import User
from app.schemas.bulk import BULK_MAX, BulkIds, BulkPatch, BulkPeriodic, BulkResult, BulkStatus
from app.schemas.evidence import EVIDENCE_NOTE_MAX, EVIDENCE_TITLE_MAX
from app.services import bulk_service, evidence_service

router = APIRouter()

CAN_WRITE = Depends(require(Perm.ASSET_WRITE))
# Los activos que el usuario no ve cuentan como inexistentes (`missing`).
SCOPE = Depends(client_scope)


@router.post("/status", response_model=BulkResult)
async def bulk_status(
    data: BulkStatus,
    allow_direct: bool = Query(
        default=False,
        description="Permitir que las herramientas que dispara el nuevo estado y tocan al objetivo "
        "sin VPS salgan por la IP del servidor",
    ),
    user: User = CAN_WRITE,
    scope: ClientScope = SCOPE,
    db: AsyncSession = Depends(get_db),
) -> BulkResult:
    """Cambia el estado de varios activos (con su nota en el historial de cada uno)."""
    return await bulk_service.change_status(db, data, allow_direct, actor=user, scope=scope)


@router.post("/patch", response_model=BulkResult)
async def bulk_patch(
    data: BulkPatch,
    user: User = CAN_WRITE,
    scope: ClientScope = SCOPE,
    db: AsyncSession = Depends(get_db),
) -> BulkResult:
    """Asigna cliente, cambia la naturaleza o añade una nota a varios activos."""
    return await bulk_service.patch(db, data, actor=user, scope=scope)


@router.post(
    "/periodic", response_model=BulkResult, dependencies=[Depends(require(Perm.TOOL_RUN))]
)
async def bulk_periodic(
    data: BulkPeriodic, scope: ClientScope = SCOPE, db: AsyncSession = Depends(get_db)
) -> BulkResult:
    """Desactiva o reactiva las herramientas periódicas de varios activos. Al desactivarlas se
    cancelan sus ejecuciones periódicas pendientes."""
    return await bulk_service.set_periodic(db, data, scope)


@router.post("/evidence", response_model=BulkResult)
async def bulk_evidence(
    asset_ids: list[uuid.UUID] = Form(...),
    file: UploadFile = File(...),
    title: str = Form(..., min_length=1, max_length=EVIDENCE_TITLE_MAX),
    note: str | None = Form(default=None, max_length=EVIDENCE_NOTE_MAX),
    user: User = CAN_WRITE,
    scope: ClientScope = SCOPE,
    db: AsyncSession = Depends(get_db),
) -> BulkResult:
    """Sube el mismo fichero como evidencia de varios activos (multipart; `asset_ids` repetido)."""
    if not 1 <= len(asset_ids) <= BULK_MAX:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Elige entre 1 y {BULK_MAX} activos",
        )
    if not title.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="El título es obligatorio"
        )
    try:
        return await bulk_service.add_evidence(
            db, asset_ids, file, title, note, actor=user, scope=scope
        )
    except evidence_service.EvidenceTooLargeError as e:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail=str(e)
        ) from e
    except evidence_service.EmptyEvidenceError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e)) from e


@router.post(
    "/delete", response_model=BulkResult, dependencies=[Depends(require(Perm.ASSET_DELETE))]
)
async def bulk_delete(
    data: BulkIds, request: Request, db: AsyncSession = Depends(get_db)
) -> BulkResult:
    """Elimina varios activos con todo lo suyo. No se puede deshacer."""
    result = await bulk_service.delete_assets(db, data.ids)
    # El cuerpo no se audita: se anotan aquí los activos borrados.
    audit_note(request, deleted=result.applied, ids=[str(i) for i in data.ids])
    return result
