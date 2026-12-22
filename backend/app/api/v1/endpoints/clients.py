import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import client_scope, require
from app.core.database import get_db
from app.core.permissions import Perm
from app.core.scope import ClientScope
from app.models.client import Client
from app.models.user import User
from app.schemas.client import ClientCreate, ClientRead, OfficialDomainsUpdate
from app.schemas.variant import VariantCounts, VariantPage, VariantScanRead, WatchedVariantRead
from app.services import client_service, credit_service, variant_service
from app.services.exceptions import ConflictError

router = APIRouter()

CAN_MANAGE = [Depends(require(Perm.CLIENT_MANAGE))]
CAN_RUN = Depends(require(Perm.TOOL_RUN))


async def _get_client_or_404(client_id: uuid.UUID, db: AsyncSession) -> Client:
    client = await client_service.get_client(db, client_id)
    if client is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found")
    return client


async def _read(db: AsyncSession, client: Client) -> ClientRead:
    count = await client_service.count_assets(db, client.id)
    credits = await credit_service.visible_statuses(db, [client.id])
    return ClientRead.model_validate(client).model_copy(
        update={"asset_count": count, "credits": credits.get(client.id)}
    )


@router.get("", response_model=list[ClientRead])
async def list_clients(
    scope: ClientScope = Depends(client_scope), db: AsyncSession = Depends(get_db)
) -> list[ClientRead]:
    """Clientes que ve el usuario (el cliente de la ruta lo comprueba `ensure_visible`)."""
    rows = await client_service.list_clients(db, scope)
    credits = await credit_service.visible_statuses(db, [c.id for c, _ in rows])
    return [
        ClientRead.model_validate(c).model_copy(
            update={"asset_count": n, "credits": credits.get(c.id)}
        )
        for c, n in rows
    ]


@router.post(
    "",
    response_model=ClientRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=CAN_MANAGE,
)
async def create_client(data: ClientCreate, db: AsyncSession = Depends(get_db)) -> ClientRead:
    try:
        client = await client_service.create_client(db, data)
    except ConflictError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from e
    # Si la configuración general de créditos se aplica a los clientes nuevos.
    await credit_service.on_client_created(db, client.id)
    return await _read(db, client)


@router.get("/{client_id}", response_model=ClientRead)
async def get_client(client_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> ClientRead:
    return await _read(db, await _get_client_or_404(client_id, db))


@router.put("/{client_id}", response_model=ClientRead, dependencies=CAN_MANAGE)
async def update_client(
    client_id: uuid.UUID, data: ClientCreate, db: AsyncSession = Depends(get_db)
) -> ClientRead:
    client = await _get_client_or_404(client_id, db)
    try:
        client = await client_service.update_client(db, client, data)
    except ConflictError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from e
    return await _read(db, client)


@router.delete("/{client_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=CAN_MANAGE)
async def delete_client(client_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> Response:
    try:
        await client_service.delete_client(db, await _get_client_or_404(client_id, db))
    except ConflictError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from e
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Dominios oficiales y dominios parecidos -----------------------------------------------


@router.put("/{client_id}/official-domains", response_model=ClientRead, dependencies=CAN_MANAGE)
async def set_official_domains(
    client_id: uuid.UUID, data: OfficialDomainsUpdate, db: AsyncSession = Depends(get_db)
) -> ClientRead:
    """Reemplaza los dominios oficiales del cliente (de ellos salen los dominios parecidos)."""
    client = await _get_client_or_404(client_id, db)
    try:
        client = await variant_service.set_official_domains(db, client, data.domains)
    except variant_service.OfficialDomainError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e)) from e
    return await _read(db, client)


@router.get("/{client_id}/variants", response_model=VariantPage)
async def list_variants(
    client_id: uuid.UUID,
    registered: bool | None = None,
    q: str | None = Query(default=None, max_length=253),
    limit: int = Query(default=1000, ge=1, le=5000),
    db: AsyncSession = Depends(get_db),
) -> VariantPage:
    """Dominios parecidos vigilados del cliente, la última comprobación y los recuentos."""
    await _get_client_or_404(client_id, db)
    total, rows = await variant_service.list_variants(
        db, client_id, registered=registered, q=q, limit=limit
    )
    scan = await variant_service.latest_scan(db, client_id)
    return VariantPage(
        total=total,
        counts=VariantCounts(**await variant_service.counts(db, client_id)),
        items=[
            WatchedVariantRead.model_validate(v).model_copy(update={"asset_id": asset_id})
            for v, asset_id in rows
        ],
        scan=VariantScanRead.model_validate(scan) if scan else None,
    )


@router.post(
    "/{client_id}/variants/scan",
    response_model=VariantScanRead,
    status_code=status.HTTP_202_ACCEPTED,
)
async def scan_variants(
    client_id: uuid.UUID,
    user: User = CAN_RUN,
    db: AsyncSession = Depends(get_db),
) -> VariantScanRead:
    """Lanza la comprobación de los dominios parecidos (DNS y RDAP) en el worker."""
    client = await _get_client_or_404(client_id, db)
    try:
        scan = await variant_service.start_scan(db, client, user)
    except ConflictError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from e
    return VariantScanRead.model_validate(scan)
