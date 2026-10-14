import uuid

from sqlalchemy import Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.models.asset import Asset, AssetStatus, AssetType, Liveness
from app.models.asset_status_change import AssetHistoryField, AssetStatusChange
from app.models.client import Client
from app.models.tool import ToolTrigger
from app.schemas.asset import AssetCreate, AssetPatch, AssetStatusUpdate, AssetUpdate
from app.services import tool_service
from app.services.exceptions import ConflictError

# Filtro de estado de vida: los valores de Liveness y «sin comprobar» (nunca se ha ejecutado).
LIVENESS_UNCHECKED = "unchecked"
LIVENESS_FILTERS = [*(v.value for v in Liveness), LIVENESS_UNCHECKED]


def _filtered(
    stmt: Select,
    *,
    client_id: uuid.UUID | None,
    unassigned: bool,
    type: AssetType | None,
    status: AssetStatus | None,
    q: str | None,
    liveness: str | None = None,
) -> Select:
    if unassigned:
        stmt = stmt.where(Asset.client_id.is_(None))
    elif client_id is not None:
        stmt = stmt.where(Asset.client_id == client_id)
    if type is not None:
        stmt = stmt.where(Asset.type == type)
    if status is not None:
        stmt = stmt.where(Asset.status == status)
    if liveness == LIVENESS_UNCHECKED:
        stmt = stmt.where(Asset.liveness_state.is_(None))
    elif liveness is not None:
        stmt = stmt.where(Asset.liveness_state == liveness)
    if q:
        pattern = f"%{q}%"
        stmt = stmt.where(
            Asset.value.ilike(pattern)
            | Asset.platform.ilike(pattern)
            | Asset.registrar.ilike(pattern)
            | Asset.notes.ilike(pattern)
        )
    return stmt


async def list_assets(
    db: AsyncSession,
    *,
    client_id: uuid.UUID | None = None,
    unassigned: bool = False,
    type: AssetType | None = None,
    status: AssetStatus | None = None,
    q: str | None = None,
    liveness: str | None = None,
    limit: int = 500,
    offset: int = 0,
) -> tuple[int, list[Asset]]:
    filters = {
        "client_id": client_id,
        "unassigned": unassigned,
        "type": type,
        "status": status,
        "q": q,
        "liveness": liveness,
    }
    total = await db.scalar(_filtered(select(func.count()).select_from(Asset), **filters)) or 0
    result = await db.execute(
        _filtered(select(Asset).options(joinedload(Asset.client)), **filters)
        .order_by(Asset.created_at.desc(), Asset.id)
        .limit(limit)
        .offset(offset)
    )
    return total, list(result.scalars().all())


async def get_asset(db: AsyncSession, asset_id: uuid.UUID) -> Asset | None:
    result = await db.execute(
        select(Asset)
        .options(joinedload(Asset.client))
        .where(Asset.id == asset_id)
        .execution_options(populate_existing=True)
    )
    return result.scalar_one_or_none()


async def create_asset(db: AsyncSession, data: AssetCreate) -> Asset:
    await _check_client(db, data.client_id)
    asset = Asset(**data.model_dump())
    asset.status_changes.append(AssetStatusChange(from_status=None, to_status=data.status))
    db.add(asset)
    await _commit(db, data)
    await tool_service.dispatch(db, asset, ToolTrigger.ON_CREATE)
    return await get_asset(db, asset.id)  # type: ignore[return-value]


async def patch_asset(db: AsyncSession, asset: Asset, data: AssetPatch) -> Asset:
    """Cliente, naturaleza, notas y fecha de detección: los únicos campos editables tras el alta.
    Los cambios de cliente y naturaleza quedan en el historial del activo."""
    fields = data.model_fields_set & {"client_id", "nature", "notes", "detected_at"}
    if "client_id" in fields and data.client_id != asset.client_id:
        client = await _check_client(db, data.client_id)
        db.add(
            AssetStatusChange(
                asset_id=asset.id,
                field=AssetHistoryField.CLIENT,
                from_value=asset.client.name if asset.client else None,
                to_value=client.name if client else None,
            )
        )
    if "nature" in fields and data.nature != asset.nature:
        db.add(
            AssetStatusChange(
                asset_id=asset.id,
                field=AssetHistoryField.NATURE,
                from_value=asset.nature.value if asset.nature else None,
                to_value=data.nature.value if data.nature else None,
            )
        )
    for field in fields:
        setattr(asset, field, getattr(data, field))
    try:
        await db.commit()
    except IntegrityError as e:
        await db.rollback()
        raise ConflictError(f"El activo {asset.value} ya está registrado para ese cliente") from e
    return await get_asset(db, asset.id)  # type: ignore[return-value]


async def change_status(db: AsyncSession, asset: Asset, data: AssetStatusUpdate) -> Asset:
    """Cambia el estado (cualquier transición es válida) y lo anota en el historial."""
    if data.status == asset.status:
        raise ConflictError("El activo ya está en ese estado")
    change = AssetStatusChange(
        asset_id=asset.id,
        from_status=asset.status,
        to_status=data.status,
        note=(data.note or "").strip() or None,
    )
    db.add(change)
    await db.flush()
    await db.refresh(change, ["changed_at"])
    asset.status = data.status
    asset.status_changed_at = change.changed_at
    await db.commit()
    await tool_service.dispatch(db, asset, ToolTrigger.ON_STATUS_CHANGE, data.status)
    return await get_asset(db, asset.id)  # type: ignore[return-value]


async def list_status_changes(db: AsyncSession, asset_id: uuid.UUID) -> list[AssetStatusChange]:
    result = await db.execute(
        select(AssetStatusChange)
        .where(AssetStatusChange.asset_id == asset_id)
        .order_by(AssetStatusChange.changed_at.desc())
    )
    return list(result.scalars().all())


async def _check_client(db: AsyncSession, client_id: uuid.UUID | None) -> Client | None:
    if client_id is None:
        return None
    client = await db.get(Client, client_id)
    if client is None:
        raise ConflictError("El cliente indicado no existe")
    return client


async def _commit(db: AsyncSession, data: AssetUpdate) -> None:
    try:
        await db.commit()
    except IntegrityError as e:
        await db.rollback()
        scope = "para ese cliente" if data.client_id else "sin cliente"
        raise ConflictError(f"El activo {data.value} ya está registrado {scope}") from e
