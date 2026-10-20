import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import ColumnElement, Select, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.attributes import set_committed_value

from app.core.scope import FULL, ClientScope
from app.models.asset import Asset
from app.models.ioc import Ioc, IocSighting
from app.schemas.ioc import IocCreate, IocRead, IocSightingRead, IocUpdate
from app.services import settings_service


def _with_sightings() -> Select:
    return select(Ioc).options(
        selectinload(Ioc.sightings).selectinload(IocSighting.asset).selectinload(Asset.client)
    )


_IOC_FIELDS = (
    "id",
    "type",
    "value",
    "tlp",
    "confidence",
    "tags",
    "notes",
    "shareable",
    "first_seen",
    "last_seen",
    "created_at",
    "updated_at",
)


def restrict(iocs: list[Ioc], scope: ClientScope) -> list[Ioc]:
    """Deja en cada IOC solo los avistamientos que ve el usuario (también cuentan en la
    exportación). Sin tocar la BD: se fija como valor cargado, no como cambio."""
    if not scope.all:
        for ioc in iocs:
            visible = [s for s in ioc.sightings if scope.allows(s.asset.client_id)]
            set_committed_value(ioc, "sightings", visible)
    return iocs


def to_read(ioc: Ioc, scope: ClientScope = FULL) -> IocRead:
    """IocRead con los avistamientos resueltos (activo, tipo y cliente de cada uno), solo los que
    ve el usuario."""
    restrict([ioc], scope)
    return IocRead(
        **{f: getattr(ioc, f) for f in _IOC_FIELDS},
        sightings=[
            IocSightingRead(
                asset_id=s.asset_id,
                asset_type=s.asset.type,
                asset_value=s.asset.value,
                client_name=s.asset.client.name if s.asset.client else None,
                source=s.source,
                context=s.context,
                first_seen=s.first_seen,
                last_seen=s.last_seen,
            )
            for s in ioc.sightings
        ],
    )


async def get_ioc(db: AsyncSession, ioc_id: uuid.UUID) -> Ioc | None:
    result = await db.execute(
        _with_sightings().where(Ioc.id == ioc_id).execution_options(populate_existing=True)
    )
    return result.scalar_one_or_none()


async def mark(
    db: AsyncSession,
    data: IocCreate,
    *,
    source: str = "manual",
    tool_run_id: uuid.UUID | None = None,
    commit: bool = True,
) -> Ioc | None:
    """Crea el IOC o reutiliza el existente (mismo tipo y valor) y anota el avistamiento en el
    activo. Las propiedades de un IOC existente (TLP, confianza…) no se pisan: se editan aparte.
    Con `commit=False` (varios en una transacción) no confirma ni devuelve el IOC."""
    now = datetime.now(UTC)
    ioc = (
        await db.execute(select(Ioc).where(Ioc.type == data.type.value, Ioc.value == data.value))
    ).scalar_one_or_none()
    if ioc is None:
        ioc = Ioc(
            type=data.type.value,
            value=data.value,
            tlp=(data.tlp or await settings_service.ioc_default_tlp(db)).value,
            confidence=data.confidence.value,
            tags=data.tags,
            notes=data.notes,
            shareable=data.shareable,
            first_seen=now,
            last_seen=now,
        )
        db.add(ioc)
        await db.flush()
    else:
        ioc.last_seen = now
        if data.tags:
            ioc.tags = sorted(set(ioc.tags) | set(data.tags))
    if data.asset_id is not None:
        sighting = (
            await db.execute(
                select(IocSighting).where(
                    IocSighting.ioc_id == ioc.id, IocSighting.asset_id == data.asset_id
                )
            )
        ).scalar_one_or_none()
        if sighting is None:
            db.add(
                IocSighting(
                    ioc_id=ioc.id,
                    asset_id=data.asset_id,
                    source=source,
                    tool_run_id=tool_run_id,
                    context=data.context,
                    first_seen=now,
                    last_seen=now,
                )
            )
        else:
            sighting.last_seen = now
            sighting.context = data.context or sighting.context
    if not commit:
        await db.flush()
        return None
    await db.commit()
    return await get_ioc(db, ioc.id)


class LastSightingError(Exception):
    """Quitar el último avistamiento borraría el IOC, y el usuario no puede borrar IOCs."""


async def unmark(
    db: AsyncSession, ioc_id: uuid.UUID, asset_id: uuid.UUID, can_delete: bool = True
) -> None:
    """Quita el avistamiento del activo. Si el IOC se queda sin avistamientos, se borra; sin
    `can_delete` (permiso de borrar IOCs), en ese caso no se toca nada (`LastSightingError`)."""
    sighting = (
        await db.execute(
            select(IocSighting).where(IocSighting.ioc_id == ioc_id, IocSighting.asset_id == asset_id)
        )
    ).scalar_one_or_none()
    if sighting is None:
        return
    await db.delete(sighting)
    await db.flush()
    remaining = await db.scalar(select(func.count()).where(IocSighting.ioc_id == ioc_id))
    if not remaining:
        if not can_delete:
            await db.rollback()
            raise LastSightingError(
                "Es su único avistamiento: quitarlo borraría el IOC y tu usuario no tiene permiso "
                "para borrar IOCs"
            )
        ioc = await db.get(Ioc, ioc_id)
        if ioc is not None:
            await db.delete(ioc)
    await db.commit()


async def update(db: AsyncSession, ioc: Ioc, data: IocUpdate) -> Ioc:
    for field in data.model_fields_set:
        value = getattr(data, field)
        if field == "notes":
            value = (value or "").strip() or None
        elif value is None:
            continue
        elif hasattr(value, "value"):
            value = value.value
        setattr(ioc, field, value)
    await db.commit()
    return await get_ioc(db, ioc.id)  # type: ignore[return-value]


async def delete(db: AsyncSession, ioc: Ioc) -> None:
    await db.delete(ioc)
    await db.commit()


# Máximo de IOCs en una exportación.
EXPORT_MAX = 50_000


def _conditions(
    *,
    type: str | None = None,
    tlp: str | None = None,
    shareable: bool | None = None,
    client_id: uuid.UUID | None = None,
    asset_id: uuid.UUID | None = None,
    q: str | None = None,
    scope: ClientScope = FULL,
) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = []
    # Los filtros por activo y cliente miran solo avistamientos visibles: si no, revelarían que
    # el IOC aparece en un activo o cliente que el usuario no ve.
    visible = scope.asset_clause()
    if not scope.all:
        conditions.append(
            exists().where(IocSighting.ioc_id == Ioc.id, IocSighting.asset_id == Asset.id, visible)
        )
    if type:
        conditions.append(Ioc.type == type)
    if tlp:
        conditions.append(Ioc.tlp == tlp)
    if shareable is not None:
        conditions.append(Ioc.shareable.is_(shareable))
    if asset_id is not None:
        conditions.append(
            exists().where(
                IocSighting.ioc_id == Ioc.id,
                IocSighting.asset_id == asset_id,
                IocSighting.asset_id == Asset.id,
                visible,
            )
        )
    if client_id is not None:
        conditions.append(
            exists().where(
                IocSighting.ioc_id == Ioc.id,
                IocSighting.asset_id == Asset.id,
                Asset.client_id == client_id,
                visible,
            )
        )
    if q:
        pattern = f"%{q}%"
        conditions.append(or_(Ioc.value.ilike(pattern), Ioc.notes.ilike(pattern)))
    return conditions


async def list_iocs(
    db: AsyncSession, *, limit: int = 200, offset: int = 0, **filters: Any
) -> tuple[int, list[Ioc]]:
    """Página de IOCs con los filtros de `_conditions`."""
    conditions = _conditions(**filters)
    total = await db.scalar(select(func.count()).select_from(Ioc).where(*conditions)) or 0
    result = await db.execute(
        _with_sightings()
        .where(*conditions)
        .order_by(Ioc.last_seen.desc(), Ioc.id)
        .limit(limit)
        .offset(offset)
    )
    return total, list(result.scalars().all())


async def list_for_export(db: AsyncSession, **filters: Any) -> list[Ioc]:
    """Todos los IOCs que cumplen los filtros (hasta EXPORT_MAX), para exportarlos."""
    result = await db.execute(
        _with_sightings()
        .where(*_conditions(**filters))
        .order_by(Ioc.type, Ioc.value)
        .limit(EXPORT_MAX)
    )
    return restrict(list(result.scalars().all()), filters.get("scope", FULL))
