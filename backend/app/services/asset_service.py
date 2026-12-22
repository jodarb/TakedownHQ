import ipaddress
import uuid
from collections.abc import Collection
from datetime import UTC, datetime
from urllib.parse import urlsplit

from sqlalchemy import Select, case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core.scope import FULL, ClientScope
from app.models.asset import Asset, AssetStatus, AssetType, Liveness
from app.models.asset_status_change import (
    CREDIT_COUNTS,
    CREDIT_EXEMPT,
    AssetHistoryField,
    AssetStatusChange,
)
from app.models.client import Client
from app.models.tool import ToolTrigger
from app.models.user import User, actor_fields
from app.models.web_capture import WebCapture
from app.schemas.asset import (
    AssetCreate,
    AssetDomainLink,
    AssetPatch,
    AssetStatusUpdate,
    AssetUpdate,
    DomainCandidate,
    WebUrlAsset,
    _normalize_url,
    normalize_domain,
)
from app.services import lifecycle_service, tool_service
from app.services.exceptions import ConflictError
from app.tools.domains import registrable_domain

# Columnas por las que se puede ordenar la lista (clave de la API → columna). El tipo y el estado
# se ordenan por el orden de su enum (el estado, por el ciclo de vida).
SORT_COLUMNS = {
    "number": Asset.number,
    "type": Asset.type,
    "value": Asset.value,
    "status": Asset.status,
    # «¿Sigue en línea?»: en línea, fuera de línea, no se pudo comprobar; sin comprobar, al final.
    "liveness": case(
        (Asset.liveness_state == Liveness.ONLINE, 0),
        (Asset.liveness_state == Liveness.OFFLINE, 1),
        (Asset.liveness_state == Liveness.UNKNOWN, 2),
    ),
    "platform": Asset.platform,
    "client": Client.name,
    "ticket": Asset.ticket,
    "detected_at": Asset.detected_at,
    "requested_at": Asset.requested_at,
    "taken_down_at": Asset.taken_down_at,
    "whois_created_at": Asset.whois_created_at,
    "created_at": Asset.created_at,
}

# Filtro de estado de vida: los valores de Liveness y «sin comprobar» (nunca se ha ejecutado).
LIVENESS_UNCHECKED = "unchecked"
LIVENESS_FILTERS = [*(v.value for v in Liveness), LIVENESS_UNCHECKED]


def _filtered(
    stmt: Select,
    *,
    client_id: uuid.UUID | None,
    unassigned: bool,
    type: AssetType | None,
    status: AssetStatus | Collection[AssetStatus] | None,
    q: str | None,
    liveness: str | None = None,
) -> Select:
    if unassigned:
        stmt = stmt.where(Asset.client_id.is_(None))
    elif client_id is not None:
        stmt = stmt.where(Asset.client_id == client_id)
    if type is not None:
        stmt = stmt.where(Asset.type == type)
    # Un estado o varios (cualquiera de ellos); una lista vacía no filtra.
    if isinstance(status, AssetStatus):
        stmt = stmt.where(Asset.status == status)
    elif status:
        stmt = stmt.where(Asset.status.in_(list(status)))
    if liveness == LIVENESS_UNCHECKED:
        stmt = stmt.where(Asset.liveness_state.is_(None))
    elif liveness is not None:
        stmt = stmt.where(Asset.liveness_state == liveness)
    if q:
        pattern = f"%{q}%"
        condition = (
            Asset.value.ilike(pattern)
            | Asset.platform.ilike(pattern)
            | Asset.registrar.ilike(pattern)
            | Asset.notes.ilike(pattern)
            | Asset.ticket.ilike(pattern)
        )
        # «12» o «#12»: también el activo con ese ID.
        digits = q.removeprefix("#")
        if digits.isdigit() and len(digits) < 10:
            condition = condition | (Asset.number == int(digits))
        stmt = stmt.where(condition)
    return stmt


async def list_assets(
    db: AsyncSession,
    *,
    client_id: uuid.UUID | None = None,
    unassigned: bool = False,
    type: AssetType | None = None,
    status: AssetStatus | Collection[AssetStatus] | None = None,
    q: str | None = None,
    liveness: str | None = None,
    sort: str = "created_at",
    order: str = "desc",
    limit: int = 500,
    offset: int = 0,
    scope: ClientScope = FULL,
) -> tuple[int, list[Asset]]:
    """Página de activos filtrados y ordenados por `sort` (SORT_COLUMNS) en `order` (asc|desc).
    Los valores vacíos van siempre al final; a igualdad, los más recientes primero. Solo los de
    los clientes que ve el usuario (`scope`)."""
    filters = {
        "client_id": client_id,
        "unassigned": unassigned,
        "type": type,
        "status": status,
        "q": q,
        "liveness": liveness,
    }
    count = scope.where(_filtered(select(func.count()).select_from(Asset), **filters))
    total = await db.scalar(count) or 0
    column = SORT_COLUMNS[sort]
    key = column.asc() if order == "asc" else column.desc()
    stmt = scope.where(_filtered(select(Asset).options(joinedload(Asset.client)), **filters))
    if sort == "client":
        stmt = stmt.outerjoin(Client, Asset.client_id == Client.id)
    result = await db.execute(
        stmt.order_by(key.nulls_last(), Asset.created_at.desc(), Asset.id)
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


async def domain_link(
    db: AsyncSession, asset: Asset, scope: ClientScope = FULL
) -> AssetDomainLink:
    """Dominios de una URL o de un dominio, para darlos de alta como activos: el host (en un dominio,
    el propio activo), su dominio registrado y los intermedios ya registrados, cada uno con el activo
    que lo registra (si hay varios, el del mismo cliente; en un dominio, él mismo)."""
    host = asset.value if asset.type == AssetType.DOMAIN else urlsplit(asset.value).hostname
    if not host:
        return AssetDomainLink(host=None, items=[])
    try:
        ipaddress.ip_address(host)
        return AssetDomainLink(host=host, items=[])
    except ValueError:
        pass
    try:
        host = normalize_domain(host)
    except ValueError:
        return AssetDomainLink(host=host, items=[])

    base = registrable_domain(host)
    labels = host.split(".")
    depth = len(base.split("."))
    candidates = [".".join(labels[i:]) for i in range(len(labels) - depth + 1)]
    result = await db.execute(
        scope.where(
            select(Asset).where(Asset.type == AssetType.DOMAIN, Asset.value.in_(candidates))
        )
    )
    found: dict[str, Asset] = {}
    for a in result.scalars().all():
        if a.value not in found or a.client_id == asset.client_id:
            found[a.value] = a
    if asset.type == AssetType.DOMAIN:
        found[asset.value] = asset
    items = [
        DomainCandidate(
            value=c,
            registrable=c == base,
            asset_id=found[c].id if c in found else None,
        )
        for c in candidates
        if c in (host, base) or c in found
    ]
    return AssetDomainLink(host=host, items=items)


async def web_url_assets(
    db: AsyncSession, asset: Asset, scope: ClientScope = FULL
) -> list[WebUrlAsset]:
    """Webs del activo (URLs visitadas por «web» y «dirbuster») que ya son activos de tipo URL,
    para que la caja «Webs» enlace a su activo en vez de ofrecer darlas de alta. Si una URL está
    registrada para varios clientes, se elige la del mismo cliente que el activo."""
    rows = await db.execute(
        select(WebCapture.requested_url)
        .where(WebCapture.asset_id == asset.id, WebCapture.requested_url.is_not(None))
        .distinct()
    )
    urls: dict[str, str] = {}
    for (raw,) in rows.all():
        try:
            urls[_normalize_url(raw)] = raw
        except ValueError:
            continue
    if not urls:
        return []
    result = await db.execute(
        scope.where(
            select(Asset).where(Asset.type == AssetType.URL, Asset.value.in_(list(urls)))
        )
    )
    found: dict[str, Asset] = {}
    for a in result.scalars().all():
        if a.value not in found or a.client_id == asset.client_id:
            found[a.value] = a
    return [WebUrlAsset(url=urls[v], asset_id=a.id) for v, a in sorted(found.items())]


async def create_asset(
    db: AsyncSession,
    data: AssetCreate,
    allow_direct: bool = False,
    actor: User | None = None,
    scope: ClientScope = FULL,
) -> Asset:
    """Alta del activo y sus herramientas de alta. `allow_direct`: el usuario acepta que las que
    tocan al objetivo sin VPS salgan por la IP del servidor (si no, esas no se lanzan). `actor`: el
    usuario que lo hace, que queda como autor en el historial (en todo este módulo). `scope`: el
    cliente tiene que ser uno de los que ve (o «sin cliente», si lo ve)."""
    await _check_client(db, data.client_id, scope)
    asset = Asset(**data.model_dump())
    if data.status == AssetStatus.TAKEN_DOWN:
        # Alta ya retirado: la fecha de retirada es la del alta (se puede corregir a mano).
        asset.taken_down_at = datetime.now(UTC)
    asset.status_changes.append(
        AssetStatusChange(from_status=None, to_status=data.status, **actor_fields(actor))
    )
    db.add(asset)
    await _commit(db, data)
    await tool_service.dispatch(db, asset, ToolTrigger.ON_CREATE, allow_direct=allow_direct)
    return await get_asset(db, asset.id)  # type: ignore[return-value]


async def patch_asset(
    db: AsyncSession,
    asset: Asset,
    data: AssetPatch,
    actor: User | None = None,
    scope: ClientScope = FULL,
) -> Asset:
    """Cliente, naturaleza, notas, ticket, «no consume crédito» y fechas de detección, solicitud y
    retirada: los únicos campos editables tras el alta. Los cambios de cliente, naturaleza y «no
    consume crédito» quedan en el historial del activo."""
    fields = data.model_fields_set & {
        "client_id",
        "nature",
        "notes",
        "detected_at",
        "requested_at",
        "ticket",
        "taken_down_at",
        "credit_exempt",
    }
    if "client_id" in fields and data.client_id != asset.client_id:
        client = await _check_client(db, data.client_id, scope)
        db.add(
            AssetStatusChange(
                asset_id=asset.id,
                field=AssetHistoryField.CLIENT,
                from_value=asset.client.name if asset.client else None,
                to_value=client.name if client else None,
                **actor_fields(actor),
            )
        )
    if "nature" in fields and data.nature != asset.nature:
        db.add(
            AssetStatusChange(
                asset_id=asset.id,
                field=AssetHistoryField.NATURE,
                from_value=asset.nature.value if asset.nature else None,
                to_value=data.nature.value if data.nature else None,
                **actor_fields(actor),
            )
        )
    if "credit_exempt" in fields and data.credit_exempt != asset.credit_exempt:
        db.add(
            AssetStatusChange(
                asset_id=asset.id,
                field=AssetHistoryField.CREDIT,
                from_value=CREDIT_EXEMPT if asset.credit_exempt else CREDIT_COUNTS,
                to_value=CREDIT_EXEMPT if data.credit_exempt else CREDIT_COUNTS,
                **actor_fields(actor),
            )
        )
    for field in fields:
        setattr(asset, field, getattr(data, field))
    # Antes del commit: tras un rollback el objeto queda expirado y no se puede leer.
    asset_id, value = asset.id, asset.value
    try:
        await db.commit()
    except IntegrityError as e:
        await db.rollback()
        raise ConflictError(f"El activo {value} ya está registrado para ese cliente") from e
    return await get_asset(db, asset_id)  # type: ignore[return-value]


async def change_status(
    db: AsyncSession,
    asset: Asset,
    data: AssetStatusUpdate,
    allow_direct: bool = False,
    actor: User | None = None,
) -> Asset:
    """Cambia el estado (cualquier transición es válida) y lo anota en el historial. `allow_direct`
    como en `create_asset`, para las herramientas que dispara el nuevo estado."""
    if data.status == asset.status:
        raise ConflictError("El activo ya está en ese estado")
    change = AssetStatusChange(
        asset_id=asset.id,
        from_status=asset.status,
        to_status=data.status,
        note=(data.note or "").strip() or None,
        **actor_fields(actor),
    )
    db.add(change)
    await db.flush()
    await db.refresh(change, ["changed_at"])
    asset.apply_status(data.status, change.changed_at)
    lifecycle_service.clear_suggestion(asset)
    await db.commit()
    await tool_service.dispatch(
        db, asset, ToolTrigger.ON_STATUS_CHANGE, data.status, allow_direct=allow_direct
    )
    return await get_asset(db, asset.id)  # type: ignore[return-value]


async def list_status_changes(db: AsyncSession, asset_id: uuid.UUID) -> list[AssetStatusChange]:
    result = await db.execute(
        select(AssetStatusChange)
        .where(AssetStatusChange.asset_id == asset_id)
        .order_by(AssetStatusChange.changed_at.desc())
    )
    return list(result.scalars().all())


async def _check_client(
    db: AsyncSession, client_id: uuid.UUID | None, scope: ClientScope = FULL
) -> Client | None:
    if not scope.allows(client_id):
        # Un cliente que no ve es, para él, uno que no existe.
        raise ConflictError(
            "Tu usuario no puede tener activos sin cliente: elige uno"
            if client_id is None
            else "El cliente indicado no existe"
        )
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
