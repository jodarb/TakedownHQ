import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.provider import Provider
from app.schemas.provider import ProviderCreate
from app.services.exceptions import ConflictError


async def list_providers(db: AsyncSession, *, active_only: bool = False) -> list[Provider]:
    stmt = select(Provider).order_by(func.lower(Provider.name))
    if active_only:
        stmt = stmt.where(Provider.active.is_(True))
    return list((await db.execute(stmt)).scalars().all())


async def get_provider(db: AsyncSession, provider_id: uuid.UUID) -> Provider | None:
    return await db.get(Provider, provider_id)


def _apply(provider: Provider, data: ProviderCreate) -> None:
    dumped = data.model_dump(mode="json")
    for field in ("name", "kinds", "asset_types", "match_rules", "channels", "notes", "active"):
        setattr(provider, field, dumped[field])


async def create_provider(db: AsyncSession, data: ProviderCreate) -> Provider:
    provider = Provider()
    _apply(provider, data)
    db.add(provider)
    await _commit(db, data.name)
    await db.refresh(provider)
    return provider


async def update_provider(db: AsyncSession, provider: Provider, data: ProviderCreate) -> Provider:
    _apply(provider, data)
    await _commit(db, data.name)
    await db.refresh(provider)
    return provider


async def delete_provider(db: AsyncSession, provider: Provider) -> None:
    await db.delete(provider)
    await db.commit()


async def _commit(db: AsyncSession, name: str) -> None:
    try:
        await db.commit()
    except IntegrityError as e:
        await db.rollback()
        raise ConflictError(f"Ya existe un proveedor llamado «{name}»") from e
