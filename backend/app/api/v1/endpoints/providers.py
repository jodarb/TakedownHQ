import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require
from app.core.database import get_db
from app.core.permissions import Perm
from app.models.provider import Provider
from app.schemas.provider import ProviderCreate, ProviderRead
from app.services import provider_service
from app.services.exceptions import ConflictError

router = APIRouter()

CAN_WRITE = [Depends(require(Perm.PROVIDER_WRITE))]
CAN_DELETE = [Depends(require(Perm.PROVIDER_DELETE))]


async def _get_provider_or_404(provider_id: uuid.UUID, db: AsyncSession) -> Provider:
    provider = await provider_service.get_provider(db, provider_id)
    if provider is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provider not found")
    return provider


@router.get("", response_model=list[ProviderRead])
async def list_providers(db: AsyncSession = Depends(get_db)) -> list[ProviderRead]:
    return [ProviderRead.model_validate(p) for p in await provider_service.list_providers(db)]


@router.post(
    "",
    response_model=ProviderRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=CAN_WRITE,
)
async def create_provider(data: ProviderCreate, db: AsyncSession = Depends(get_db)) -> ProviderRead:
    try:
        provider = await provider_service.create_provider(db, data)
    except ConflictError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from e
    return ProviderRead.model_validate(provider)


@router.get("/{provider_id}", response_model=ProviderRead)
async def get_provider(provider_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> ProviderRead:
    return ProviderRead.model_validate(await _get_provider_or_404(provider_id, db))


@router.put("/{provider_id}", response_model=ProviderRead, dependencies=CAN_WRITE)
async def update_provider(
    provider_id: uuid.UUID, data: ProviderCreate, db: AsyncSession = Depends(get_db)
) -> ProviderRead:
    provider = await _get_provider_or_404(provider_id, db)
    try:
        provider = await provider_service.update_provider(db, provider, data)
    except ConflictError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from e
    return ProviderRead.model_validate(provider)


@router.delete("/{provider_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=CAN_DELETE)
async def delete_provider(provider_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> Response:
    await provider_service.delete_provider(db, await _get_provider_or_404(provider_id, db))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
