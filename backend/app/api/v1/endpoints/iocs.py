import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.asset import Asset
from app.models.ioc import Ioc, IocType, Tlp
from app.schemas.ioc import IocCreate, IocPage, IocRead, IocUpdate
from app.services import ioc_service

router = APIRouter()


async def _get_or_404(ioc_id: uuid.UUID, db: AsyncSession) -> Ioc:
    ioc = await ioc_service.get_ioc(db, ioc_id)
    if ioc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="IOC not found")
    return ioc


@router.get("", response_model=IocPage)
async def list_iocs(
    type: IocType | None = None,
    tlp: Tlp | None = None,
    shareable: bool | None = None,
    client_id: uuid.UUID | None = None,
    asset_id: uuid.UUID | None = None,
    q: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=200, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> IocPage:
    total, items = await ioc_service.list_iocs(
        db,
        type=type.value if type else None,
        tlp=tlp.value if tlp else None,
        shareable=shareable,
        client_id=client_id,
        asset_id=asset_id,
        q=q.strip() if q else None,
        limit=limit,
        offset=offset,
    )
    return IocPage(total=total, items=[ioc_service.to_read(i) for i in items])


@router.post("", response_model=IocRead, status_code=status.HTTP_201_CREATED)
async def mark_ioc(data: IocCreate, db: AsyncSession = Depends(get_db)) -> IocRead:
    """Marca un valor como IOC (o reutiliza el existente) y anota el avistamiento en el activo."""
    if data.asset_id is not None and await db.get(Asset, data.asset_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")
    return ioc_service.to_read(await ioc_service.mark(db, data))


@router.get("/{ioc_id}", response_model=IocRead)
async def get_ioc(ioc_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> IocRead:
    return ioc_service.to_read(await _get_or_404(ioc_id, db))


@router.patch("/{ioc_id}", response_model=IocRead)
async def update_ioc(
    ioc_id: uuid.UUID, data: IocUpdate, db: AsyncSession = Depends(get_db)
) -> IocRead:
    ioc = await _get_or_404(ioc_id, db)
    return ioc_service.to_read(await ioc_service.update(db, ioc, data))


@router.delete("/{ioc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_ioc(ioc_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> Response:
    await ioc_service.delete(db, await _get_or_404(ioc_id, db))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{ioc_id}/sightings/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
async def unmark_ioc(
    ioc_id: uuid.UUID, asset_id: uuid.UUID, db: AsyncSession = Depends(get_db)
) -> Response:
    """Desmarca el IOC en un activo. Si se queda sin avistamientos, se borra."""
    await ioc_service.unmark(db, ioc_id, asset_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
