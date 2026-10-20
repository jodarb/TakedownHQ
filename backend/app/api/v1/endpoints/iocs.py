import json
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import client_scope, require
from app.core.database import get_db
from app.core.permissions import Perm, has_perm
from app.core.scope import ClientScope
from app.models.asset import Asset
from app.models.ioc import Ioc, IocType, Tlp
from app.models.user import User
from app.schemas.ioc import (
    ExportFormat,
    ExportTlp,
    IocCreate,
    IocExportSummary,
    IocPage,
    IocRead,
    IocUpdate,
)
from app.services import ioc_export, ioc_service

router = APIRouter()

CAN_WRITE_USER = Depends(require(Perm.IOC_WRITE))
CAN_WRITE = [CAN_WRITE_USER]
SCOPE = Depends(client_scope)


async def _get_or_404(ioc_id: uuid.UUID, db: AsyncSession) -> Ioc:
    ioc = await ioc_service.get_ioc(db, ioc_id)
    if ioc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="IOC not found")
    return ioc


def ioc_filters(
    type: IocType | None = None,
    tlp: Tlp | None = None,
    shareable: bool | None = None,
    client_id: uuid.UUID | None = None,
    asset_id: uuid.UUID | None = None,
    q: str | None = Query(default=None, max_length=200),
    scope: ClientScope = SCOPE,
) -> dict[str, Any]:
    """Filtros de la lista de IOCs; la exportación usa los mismos. Incluyen la visibilidad del
    usuario (`scope`): solo IOCs con algún avistamiento que vea, y solo esos avistamientos."""
    return {
        "type": type.value if type else None,
        "tlp": tlp.value if tlp else None,
        "shareable": shareable,
        "client_id": client_id,
        "asset_id": asset_id,
        "q": q.strip() if q else None,
        "scope": scope,
    }


@router.get("", response_model=IocPage)
async def list_iocs(
    filters: dict[str, Any] = Depends(ioc_filters),
    limit: int = Query(default=200, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> IocPage:
    total, items = await ioc_service.list_iocs(db, limit=limit, offset=offset, **filters)
    return IocPage(total=total, items=[ioc_service.to_read(i, filters["scope"]) for i in items])


# Antes que /{ioc_id}: si no, «export» se tomaría por un id.
@router.get("/export/summary", response_model=IocExportSummary)
async def export_summary(
    filters: dict[str, Any] = Depends(ioc_filters),
    max_tlp: ExportTlp = ExportTlp.AMBER,
    db: AsyncSession = Depends(get_db),
) -> IocExportSummary:
    """Cuántos IOCs de los filtrados se exportarían y por qué se quedan fuera los demás."""
    iocs = await ioc_service.list_for_export(db, **filters)
    return IocExportSummary(**ioc_export.summary(iocs, Tlp(max_tlp.value)))


_EXPORT_MEDIA = {
    ExportFormat.CSV: ("text/csv; charset=utf-8", "csv"),
    ExportFormat.STIX: ("application/stix+json;version=2.1", "stix.json"),
    ExportFormat.MISP: ("application/json", "misp.json"),
}


@router.get("/export")
async def export_iocs(
    format: ExportFormat,
    filters: dict[str, Any] = Depends(ioc_filters),
    max_tlp: ExportTlp = ExportTlp.AMBER,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Exporta los IOCs filtrados que sean compartibles y con TLP hasta `max_tlp` (RED nunca), como
    fichero adjunto: CSV, bundle STIX 2.1 (OpenCTI) o evento MISP."""
    iocs = ioc_export.exportable(
        await ioc_service.list_for_export(db, **filters), Tlp(max_tlp.value)
    )
    if not iocs:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No hay IOCs compartibles con ese TLP entre los filtrados",
        )
    now = datetime.now(UTC)
    if format == ExportFormat.CSV:
        content = ioc_export.to_csv(iocs)
    elif format == ExportFormat.STIX:
        content = ioc_export.to_stix(iocs)
    else:
        info = f"TakedownHQ · {len(iocs)} IOCs exportados el {now:%Y-%m-%d %H:%M} UTC"
        content = json.dumps(ioc_export.to_misp(iocs, info, now), ensure_ascii=False, indent=2)
    media_type, extension = _EXPORT_MEDIA[format]
    filename = f"takedownhq-iocs-{now:%Y%m%d-%H%M}.{extension}"
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post(
    "", response_model=IocRead, status_code=status.HTTP_201_CREATED, dependencies=CAN_WRITE
)
async def mark_ioc(
    data: IocCreate, scope: ClientScope = SCOPE, db: AsyncSession = Depends(get_db)
) -> IocRead:
    """Marca un valor como IOC (o reutiliza el existente) y anota el avistamiento en el activo."""
    if data.asset_id is None:
        # Un IOC sin avistamientos solo lo vería quien ve todos los clientes.
        if not scope.all:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Indica el activo en el que se ha visto",
            )
    else:
        asset = await db.get(Asset, data.asset_id)
        if asset is None or not scope.allows(asset.client_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")
    ioc = await ioc_service.mark(db, data)
    assert ioc is not None
    return ioc_service.to_read(ioc, scope)


@router.get("/{ioc_id}", response_model=IocRead)
async def get_ioc(
    ioc_id: uuid.UUID, scope: ClientScope = SCOPE, db: AsyncSession = Depends(get_db)
) -> IocRead:
    return ioc_service.to_read(await _get_or_404(ioc_id, db), scope)


@router.patch("/{ioc_id}", response_model=IocRead, dependencies=CAN_WRITE)
async def update_ioc(
    ioc_id: uuid.UUID,
    data: IocUpdate,
    scope: ClientScope = SCOPE,
    db: AsyncSession = Depends(get_db),
) -> IocRead:
    ioc = await _get_or_404(ioc_id, db)
    return ioc_service.to_read(await ioc_service.update(db, ioc, data), scope)


@router.delete(
    "/{ioc_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require(Perm.IOC_DELETE))],
)
async def delete_ioc(ioc_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> Response:
    await ioc_service.delete(db, await _get_or_404(ioc_id, db))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{ioc_id}/sightings/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
async def unmark_ioc(
    ioc_id: uuid.UUID,
    asset_id: uuid.UUID,
    user: User = CAN_WRITE_USER,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Desmarca el IOC en un activo. Si se queda sin avistamientos, se borra (solo con permiso de
    borrar IOCs; si no, 403 y no se toca)."""
    try:
        await ioc_service.unmark(
            db, ioc_id, asset_id, can_delete=has_perm(user, Perm.IOC_DELETE)
        )
    except ioc_service.LastSightingError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e)) from e
    return Response(status_code=status.HTTP_204_NO_CONTENT)
