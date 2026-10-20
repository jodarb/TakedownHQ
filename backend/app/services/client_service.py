import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.scope import FULL, ClientScope
from app.models.asset import Asset
from app.models.client import Client
from app.schemas.client import ClientCreate
from app.services.exceptions import ConflictError


async def list_clients(
    db: AsyncSession, scope: ClientScope = FULL
) -> list[tuple[Client, int]]:
    """Clientes ordenados por nombre, con su número de activos; solo los que ve el usuario."""
    counts = (
        select(Asset.client_id, func.count().label("n"))
        .group_by(Asset.client_id)
        .subquery()
    )
    stmt = (
        select(Client, func.coalesce(counts.c.n, 0))
        .outerjoin(counts, counts.c.client_id == Client.id)
        .order_by(func.lower(Client.name))
    )
    if not scope.all:
        stmt = stmt.where(Client.id.in_(scope.client_ids))
    result = await db.execute(stmt)
    return [(client, count) for client, count in result.all()]


async def get_client(db: AsyncSession, client_id: uuid.UUID) -> Client | None:
    return await db.get(Client, client_id)


async def count_assets(db: AsyncSession, client_id: uuid.UUID) -> int:
    return await db.scalar(
        select(func.count()).select_from(Asset).where(Asset.client_id == client_id)
    ) or 0


async def create_client(db: AsyncSession, data: ClientCreate) -> Client:
    client = Client(name=data.name, notes=data.notes)
    db.add(client)
    await _commit(db, data.name)
    await db.refresh(client)
    return client


async def update_client(db: AsyncSession, client: Client, data: ClientCreate) -> Client:
    client.name = data.name
    client.notes = data.notes
    await _commit(db, data.name)
    await db.refresh(client)
    return client


async def delete_client(db: AsyncSession, client: Client) -> None:
    if await count_assets(db, client.id):
        raise ConflictError("El cliente tiene activos asociados; reasígnalos o elimínalos antes")
    await db.delete(client)
    await db.commit()


async def _commit(db: AsyncSession, name: str) -> None:
    try:
        await db.commit()
    except IntegrityError as e:
        await db.rollback()
        raise ConflictError(f"Ya existe un cliente llamado «{name}»") from e
