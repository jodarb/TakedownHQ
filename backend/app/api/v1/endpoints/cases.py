"""Casos de takedown (services/case_service.py).

- `asset_router` (bajo `/assets/{asset_id}/cases`): los casos de un activo (cada uno, una petición
  a una vía), sus eventos y sus evidencias. La visibilidad la da el activo de la ruta
  (`ensure_visible`); el caso se busca siempre dentro de ese activo.
- `router` (`/cases`): la lista de casos, filtrada por los clientes que ve el usuario.

Leer solo requiere sesión; escribir, `Perm.ASSET_WRITE` (el caso es parte del seguimiento del
activo, como su estado)."""

import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import client_scope, require
from app.core.database import get_db
from app.core.permissions import Perm
from app.core.scope import ClientScope
from app.models.asset import Asset
from app.models.takedown_case import CaseStatus
from app.models.user import User
from app.schemas.takedown_case import (
    CaseEventCreate,
    CaseEvidenceAttach,
    TakedownCaseCreate,
    TakedownCaseList,
    TakedownCaseRead,
    TakedownCaseUpdate,
)
from app.services import asset_service, case_service
from app.services.email_parse import EMAIL_MAX_BYTES, EmailParseError, ParsedEmail, parse_email
from app.services.exceptions import ConflictError

router = APIRouter()
asset_router = APIRouter()

CAN_WRITE = Depends(require(Perm.ASSET_WRITE))


async def _asset(asset_id: uuid.UUID, db: AsyncSession) -> Asset:
    asset = await asset_service.get_asset(db, asset_id)
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")
    return asset


def _errors(e: Exception) -> HTTPException:
    if isinstance(e, ConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    if isinstance(e, case_service.CaseNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e))


_HANDLED = (ConflictError, case_service.CaseNotFoundError, case_service.InvalidReferenceError)


# --- Lista ---------------------------------------------------------------------------------


@router.get("", response_model=TakedownCaseList)
async def list_cases(
    case_status: CaseStatus | None = Query(default=None, alias="status"),
    is_open: bool | None = Query(default=None, alias="open"),
    client_id: uuid.UUID | None = None,
    provider_id: uuid.UUID | None = None,
    q: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    scope: ClientScope = Depends(client_scope),
    db: AsyncSession = Depends(get_db),
) -> TakedownCaseList:
    """Casos visibles para el usuario: los abiertos primero y, dentro, por actividad reciente.
    `open=true` da los pendientes de enviar y los enviados; `open=false`, los resueltos. `q` busca
    en el valor del activo, el proveedor y la referencia."""
    total, items = await case_service.list_cases(
        db,
        scope,
        status=case_status,
        open_only=is_open,
        client_id=client_id,
        provider_id=provider_id,
        q=q,
        limit=limit,
        offset=offset,
    )
    return TakedownCaseList(total=total, items=items)


# --- Casos de un activo --------------------------------------------------------------------


async def _case(asset: Asset, case_id: uuid.UUID, db: AsyncSession):
    try:
        return await case_service.get_case(db, asset.id, case_id)
    except _HANDLED as e:
        raise _errors(e) from e


@asset_router.get("/{asset_id}/cases", response_model=list[TakedownCaseRead])
async def list_asset_cases(
    asset_id: uuid.UUID, db: AsyncSession = Depends(get_db)
) -> list[TakedownCaseRead]:
    """Los casos del activo, los abiertos primero y, dentro, del más reciente al más antiguo."""
    asset = await _asset(asset_id, db)
    cases = await case_service.list_asset_cases(db, asset.id)
    return [case_service.to_read(c, asset) for c in cases]


@asset_router.post(
    "/{asset_id}/cases", response_model=TakedownCaseRead, status_code=status.HTTP_201_CREATED
)
async def open_asset_case(
    asset_id: uuid.UUID,
    data: TakedownCaseCreate,
    user: User = CAN_WRITE,
    db: AsyncSession = Depends(get_db),
) -> TakedownCaseRead:
    """Caso nuevo: la petición a una vía, pendiente de enviar o ya enviada, con sus evidencias y el
    correo enviado (evidencias del activo que pasan al caso)."""
    asset = await _asset(asset_id, db)
    try:
        case = await case_service.open_case(db, asset, data, actor=user)
    except _HANDLED as e:
        raise _errors(e) from e
    return case_service.to_read(case, asset)


@asset_router.post(
    "/{asset_id}/cases/parse-email", response_model=ParsedEmail, dependencies=[CAN_WRITE]
)
async def parse_case_email(
    asset_id: uuid.UUID,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> ParsedEmail:
    """Lee un correo ya enviado (.eml) para rellenar un caso: destinatarios, asunto, fecha, texto y
    el SHA-256 de cada adjunto. No guarda nada."""
    await _asset(asset_id, db)
    raw = await file.read(EMAIL_MAX_BYTES + 1)
    if len(raw) > EMAIL_MAX_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"El correo supera {EMAIL_MAX_BYTES // (1024 * 1024)} MB",
        )
    try:
        return parse_email(raw)
    except EmailParseError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e)) from e


@asset_router.patch("/{asset_id}/cases/{case_id}", response_model=TakedownCaseRead)
async def update_asset_case(
    asset_id: uuid.UUID,
    case_id: uuid.UUID,
    data: TakedownCaseUpdate,
    user: User = CAN_WRITE,
    db: AsyncSession = Depends(get_db),
) -> TakedownCaseRead:
    """Canal, asunto, texto, referencia, estado de la petición (con `note` para el evento),
    correo enviado, notas, y cerrar o reabrir."""
    asset = await _asset(asset_id, db)
    case = await _case(asset, case_id, db)
    try:
        case = await case_service.update_case(db, asset, case, data, actor=user)
    except _HANDLED as e:
        raise _errors(e) from e
    return case_service.to_read(case, asset)


@asset_router.post(
    "/{asset_id}/cases/{case_id}/evidence/attach",
    response_model=TakedownCaseRead,
    dependencies=[CAN_WRITE],
)
async def attach_case_evidence(
    asset_id: uuid.UUID,
    case_id: uuid.UUID,
    data: CaseEvidenceAttach,
    db: AsyncSession = Depends(get_db),
) -> TakedownCaseRead:
    """Anexa al caso evidencias del activo que aún no son de ningún caso (p. ej. las que guardan
    las herramientas)."""
    asset = await _asset(asset_id, db)
    case = await _case(asset, case_id, db)
    try:
        case = await case_service.attach_evidence(db, asset, case, data.evidence_ids)
    except _HANDLED as e:
        raise _errors(e) from e
    return case_service.to_read(case, asset)


@asset_router.post(
    "/{asset_id}/cases/{case_id}/events",
    response_model=TakedownCaseRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_case_event(
    asset_id: uuid.UUID,
    case_id: uuid.UUID,
    data: CaseEventCreate,
    user: User = CAN_WRITE,
    db: AsyncSession = Depends(get_db),
) -> TakedownCaseRead:
    """Respuesta del proveedor o nota del analista en la cronología del caso."""
    asset = await _asset(asset_id, db)
    case = await _case(asset, case_id, db)
    case = await case_service.add_event(db, asset, case, data, actor=user)
    return case_service.to_read(case, asset)


@asset_router.delete(
    "/{asset_id}/cases/{case_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[CAN_WRITE],
)
async def delete_asset_case(
    asset_id: uuid.UUID, case_id: uuid.UUID, db: AsyncSession = Depends(get_db)
) -> Response:
    """Solo los pendientes de enviar. Sus evidencias vuelven al activo."""
    asset = await _asset(asset_id, db)
    case = await _case(asset, case_id, db)
    try:
        await case_service.delete_case(db, case)
    except _HANDLED as e:
        raise _errors(e) from e
    return Response(status_code=status.HTTP_204_NO_CONTENT)
