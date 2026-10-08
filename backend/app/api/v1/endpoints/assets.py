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
    AssetSubdomains,
    AssetUpdate,
)
from app.schemas.tool import AssetPropertyChangeRead, ToolRunPage, ToolRunRead
from app.schemas.takedown import TakedownRoutes
from app.services import asset_service, takedown_service, tool_service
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


@router.get("/{asset_id}/takedown-routes", response_model=TakedownRoutes)
async def get_asset_takedown_routes(
    asset_id: uuid.UUID, db: AsyncSession = Depends(get_db)
) -> TakedownRoutes:
    """Vías de takedown sugeridas, ordenadas por prioridad (se calculan al consultarlas)."""
    return await takedown_service.routes_for(db, await _get_asset_or_404(asset_id, db))


@router.get("/{asset_id}/subdomains", response_model=AssetSubdomains)
async def list_asset_subdomains(
    asset_id: uuid.UUID, db: AsyncSession = Depends(get_db)
) -> AssetSubdomains:
    """Listado de subdominios descubiertos (herramienta «subdomains»)."""
    asset = await _get_asset_or_404(asset_id, db)
    return AssetSubdomains(count=asset.subdomain_count, items=asset.subdomains or [])


@router.post(
    "/{asset_id}/tools/{tool_key}/runs",
    response_model=ToolRunRead,
    status_code=status.HTTP_202_ACCEPTED,
)
async def run_asset_tool(
    asset_id: uuid.UUID, tool_key: str, db: AsyncSession = Depends(get_db)
) -> ToolRunRead:
    """Lanza manualmente una herramienta sobre el activo (se ejecuta en el worker)."""
    asset = await _get_asset_or_404(asset_id, db)
    try:
        run = await tool_service.run_manually(db, asset, tool_key)
    except tool_service.ToolNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tool not found") from e
    except tool_service.ToolNotApplicableError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from e
    return ToolRunRead.model_validate(run)


@router.get("/{asset_id}/tool-runs", response_model=ToolRunPage)
async def list_asset_tool_runs(
    asset_id: uuid.UUID,
    tool_key: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> ToolRunPage:
    """Ejecuciones de herramientas sobre el activo, de la más reciente a la más antigua."""
    await _get_asset_or_404(asset_id, db)
    total, runs = await tool_service.list_runs(
        db, asset_id, tool_key=tool_key, limit=limit, offset=offset
    )
    return ToolRunPage(total=total, items=[ToolRunRead.model_validate(r) for r in runs])


@router.get("/{asset_id}/property-changes", response_model=list[AssetPropertyChangeRead])
async def list_asset_property_changes(
    asset_id: uuid.UUID, db: AsyncSession = Depends(get_db)
) -> list[AssetPropertyChangeRead]:
    """Log de propiedades del activo modificadas por herramientas."""
    await _get_asset_or_404(asset_id, db)
    changes = await tool_service.list_property_changes(db, asset_id)
    return [AssetPropertyChangeRead.model_validate(c) for c in changes]


@router.delete("/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_asset(asset_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> Response:
    await asset_service.delete_asset(db, await _get_asset_or_404(asset_id, db))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
