import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.asset import Asset, AssetStatus, AssetType
from app.schemas.asset import (
    AssetCreate,
    AssetPage,
    AssetRead,
    AssetStatusChangeRead,
    AssetStatusUpdate,
    AssetUpdate,
)
from app.services import asset_service
from app.services.exceptions import ConflictError

router = APIRouter()


async def _get_asset_or_404(asset_id: uuid.UUID, db: AsyncSession) -> Asset:
    asset = await asset_service.get_asset(db, asset_id)
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")
    return asset


@router.get("", response_model=AssetPage)
async def list_assets(
    client_id: uuid.UUID | None = None,
    unassigned: bool = Query(default=False, description="Solo activos sin cliente"),
    type: AssetType | None = None,
    # Alias: `status` ya es el módulo de códigos HTTP de FastAPI en este archivo.
    asset_status: AssetStatus | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=500, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> AssetPage:
    total, assets = await asset_service.list_assets(
        db,
        client_id=client_id,
        unassigned=unassigned,
        type=type,
        status=asset_status,
        q=q.strip() if q else None,
        limit=limit,
        offset=offset,
    )
    return AssetPage(total=total, items=[AssetRead.model_validate(t) for t in assets])


@router.post("", response_model=AssetRead, status_code=status.HTTP_201_CREATED)
async def create_asset(data: AssetCreate, db: AsyncSession = Depends(get_db)) -> AssetRead:
    try:
        asset = await asset_service.create_asset(db, data)
    except ConflictError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from e
    return AssetRead.model_validate(asset)


@router.get("/{asset_id}", response_model=AssetRead)
async def get_asset(asset_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> AssetRead:
    return AssetRead.model_validate(await _get_asset_or_404(asset_id, db))


@router.put("/{asset_id}", response_model=AssetRead)
async def update_asset(
    asset_id: uuid.UUID, data: AssetUpdate, db: AsyncSession = Depends(get_db)
) -> AssetRead:
    asset = await _get_asset_or_404(asset_id, db)
    try:
        asset = await asset_service.update_asset(db, asset, data)
    except ConflictError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from e
    return AssetRead.model_validate(asset)


@router.post("/{asset_id}/status", response_model=AssetRead)
async def change_asset_status(
    asset_id: uuid.UUID, data: AssetStatusUpdate, db: AsyncSession = Depends(get_db)
) -> AssetRead:
    asset = await _get_asset_or_404(asset_id, db)
    try:
        asset = await asset_service.change_status(db, asset, data)
    except ConflictError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from e
    return AssetRead.model_validate(asset)


@router.get("/{asset_id}/history", response_model=list[AssetStatusChangeRead])
async def list_asset_history(
    asset_id: uuid.UUID, db: AsyncSession = Depends(get_db)
) -> list[AssetStatusChangeRead]:
    await _get_asset_or_404(asset_id, db)
    changes = await asset_service.list_status_changes(db, asset_id)
    return [AssetStatusChangeRead.model_validate(c) for c in changes]


@router.delete("/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_asset(asset_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> Response:
    await asset_service.delete_asset(db, await _get_asset_or_404(asset_id, db))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
