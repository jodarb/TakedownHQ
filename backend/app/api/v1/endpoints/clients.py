import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import client_scope, require
from app.core.database import get_db
from app.core.permissions import Perm
from app.core.scope import ClientScope
from app.models.client import Client
from app.schemas.client import ClientCreate, ClientRead
from app.services import client_service, credit_service
from app.services.exceptions import ConflictError

router = APIRouter()

CAN_MANAGE = [Depends(require(Perm.CLIENT_MANAGE))]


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
