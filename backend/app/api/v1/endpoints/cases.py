"""Casos de takedown (services/case_service.py).

- `asset_router` (bajo `/assets/{asset_id}/case`): el caso de un activo, sus solicitudes y sus
  eventos. La visibilidad la da el activo de la ruta (`ensure_visible`).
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
from app.models.takedown_case import CaseStatus, RequestStatus, TakedownCase
from app.models.user import User
from app.schemas.takedown_case import (
    RequestEventCreate,
    TakedownCaseCreate,
    TakedownCaseList,
    TakedownCaseRead,
    TakedownCaseUpdate,
    TakedownRequestCreate,
    TakedownRequestUpdate,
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


async def _case(asset: Asset, db: AsyncSession) -> TakedownCase:
    case = await case_service.get_case(db, asset.id)
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="El activo no tiene caso")
    return case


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
    request_status: RequestStatus | None = None,
    client_id: uuid.UUID | None = None,
    provider_id: uuid.UUID | None = None,
    q: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    scope: ClientScope = Depends(client_scope),
    db: AsyncSession = Depends(get_db),
) -> TakedownCaseList:
    """Casos visibles para el usuario: los abiertos primero y, dentro, por actividad reciente.
    `q` busca en el valor del activo, el proveedor y la referencia de sus solicitudes."""
    total, items = await case_service.list_cases(
        db,
        scope,
        status=case_status,
        request_status=request_status,
        client_id=client_id,
        provider_id=provider_id,
        q=q,
        limit=limit,
        offset=offset,
    )
    return TakedownCaseList(total=total, items=items)


# --- Caso de un activo ---------------------------------------------------------------------


@asset_router.get("/{asset_id}/case", response_model=TakedownCaseRead | None)
async def get_asset_case(
    asset_id: uuid.UUID, db: AsyncSession = Depends(get_db)
) -> TakedownCaseRead | None:
    """El caso del activo, o `null` si aún no tiene."""
    asset = await _asset(asset_id, db)
    case = await case_service.get_case(db, asset.id)
    return case_service.to_read(case, asset) if case else None


@asset_router.post(
    "/{asset_id}/case", response_model=TakedownCaseRead, status_code=status.HTTP_201_CREATED
)
async def open_asset_case(
    asset_id: uuid.UUID,
    data: TakedownCaseCreate,
    user: User = CAN_WRITE,
    db: AsyncSession = Depends(get_db),
) -> TakedownCaseRead:
    asset = await _asset(asset_id, db)
    try:
        case = await case_service.open_case(db, asset, data, actor=user)
    except _HANDLED as e:
        raise _errors(e) from e
    return case_service.to_read(case, asset)


@asset_router.patch("/{asset_id}/case", response_model=TakedownCaseRead, dependencies=[CAN_WRITE])
async def update_asset_case(
    asset_id: uuid.UUID, data: TakedownCaseUpdate, db: AsyncSession = Depends(get_db)
) -> TakedownCaseRead:
    """Cerrar o reabrir el caso, y sus notas."""
    asset = await _asset(asset_id, db)
    case = await case_service.update_case(db, await _case(asset, db), data)
    return case_service.to_read(case, asset)


@asset_router.post(
    "/{asset_id}/case/requests",
    response_model=TakedownCaseRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_case_request(
    asset_id: uuid.UUID,
    data: TakedownRequestCreate,
    user: User = CAN_WRITE,
    db: AsyncSession = Depends(get_db),
) -> TakedownCaseRead:
    """Solicitud a una vía, como borrador o ya enviada. Abre el caso si el activo no tiene."""
    asset = await _asset(asset_id, db)
    try:
        case = await case_service.create_request(db, asset, data, actor=user)
    except _HANDLED as e:
        raise _errors(e) from e
    return case_service.to_read(case, asset)


@asset_router.post(
    "/{asset_id}/case/parse-email", response_model=ParsedEmail, dependencies=[CAN_WRITE]
)
async def parse_case_email(
    asset_id: uuid.UUID,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> ParsedEmail:
    """Lee un correo ya enviado (.eml) para rellenar una solicitud: destinatarios, asunto, fecha,
    texto y el SHA-256 de cada adjunto. No guarda nada."""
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


@asset_router.patch("/{asset_id}/case/requests/{request_id}", response_model=TakedownCaseRead)
async def update_case_request(
    asset_id: uuid.UUID,
    request_id: uuid.UUID,
    data: TakedownRequestUpdate,
    user: User = CAN_WRITE,
    db: AsyncSession = Depends(get_db),
) -> TakedownCaseRead:
    asset = await _asset(asset_id, db)
    try:
        case = await case_service.update_request(
            db, asset, await _case(asset, db), request_id, data, actor=user
        )
    except _HANDLED as e:
        raise _errors(e) from e
    return case_service.to_read(case, asset)


@asset_router.post(
    "/{asset_id}/case/requests/{request_id}/events",
    response_model=TakedownCaseRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_case_request_event(
    asset_id: uuid.UUID,
    request_id: uuid.UUID,
    data: RequestEventCreate,
    user: User = CAN_WRITE,
    db: AsyncSession = Depends(get_db),
) -> TakedownCaseRead:
    """Respuesta del proveedor o nota del analista en la cronología de la solicitud."""
    asset = await _asset(asset_id, db)
    try:
        case = await case_service.add_event(
            db, asset, await _case(asset, db), request_id, data, actor=user
        )
    except _HANDLED as e:
        raise _errors(e) from e
    return case_service.to_read(case, asset)


@asset_router.delete(
    "/{asset_id}/case/requests/{request_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[CAN_WRITE],
)
async def delete_case_request(
    asset_id: uuid.UUID, request_id: uuid.UUID, db: AsyncSession = Depends(get_db)
) -> Response:
    """Solo borradores."""
    asset = await _asset(asset_id, db)
    try:
        await case_service.delete_request(db, asset, await _case(asset, db), request_id)
    except _HANDLED as e:
        raise _errors(e) from e
    return Response(status_code=status.HTTP_204_NO_CONTENT)
