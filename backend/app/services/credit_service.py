"""Clientes con créditos (Configuración → Créditos; ver models/client_credit.py).

El consumo no se guarda: se cuenta al consultarlo. Un crédito = un activo del cliente dado de alta
desde `starts_at` y sin «No consume crédito». Los periodos son naturales y en UTC (día 1 del mes,
del trimestre o del año). Con la opción general desactivada no se calcula nada."""

import uuid
from collections.abc import Iterable
from datetime import UTC, datetime

from sqlalchemy import case, false, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.asset import Asset
from app.models.client import Client
from app.models.client_credit import ClientCredit, CreditMode, CreditPeriod
from app.schemas.credit import (
    ClientCreditRow,
    ClientCreditStatus,
    ClientCreditUpdate,
    CreditDefaults,
    CreditOverview,
    CreditPlan,
    CreditSettingsUpdate,
)
from app.services import client_service, settings_service
from app.services.exceptions import ConflictError

_MONTHS = {CreditPeriod.MONTH: 1, CreditPeriod.QUARTER: 3, CreditPeriod.YEAR: 12}


def _index(period: CreditPeriod, at: datetime) -> int:
    """Número de periodo de una fecha (cuenta continua desde el año 0)."""
    at = at.astimezone(UTC)
    return (at.year * 12 + at.month - 1) // _MONTHS[period]


def _start_of(period: CreditPeriod, index: int) -> datetime:
    month = index * _MONTHS[period]
    return datetime(month // 12, month % 12 + 1, 1, tzinfo=UTC)


def period_bounds(period: CreditPeriod, at: datetime) -> tuple[datetime, datetime]:
    """Inicio del periodo que contiene `at` y el del siguiente (cuando se renueva)."""
    index = _index(period, at)
    return _start_of(period, index), _start_of(period, index + 1)


def periods_since(period: CreditPeriod, start: datetime, now: datetime) -> int:
    """Periodos desde el que contiene `start` hasta el actual, ambos incluidos (mínimo 1)."""
    return max(1, _index(period, now) - _index(period, start) + 1)


def _status(row: ClientCredit, used_total: int, used_period: int, now: datetime) -> ClientCreditStatus:
    base = {
        "mode": CreditMode(row.mode),
        "amount": row.amount,
        "period": CreditPeriod(row.period) if row.period else None,
        "carry_over": row.carry_over,
        "starts_at": row.starts_at,
    }
    if row.mode == CreditMode.FIXED or row.period is None:
        return ClientCreditStatus(
            **base, available=row.amount, used=used_total, remaining=row.amount - used_total
        )
    period = CreditPeriod(row.period)
    start, end = period_bounds(period, now)
    if not row.carry_over:
        return ClientCreditStatus(
            **base,
            period_start=start,
            period_end=end,
            available=row.amount,
            used=used_period,
            remaining=row.amount - used_period,
        )
    remaining = row.amount * periods_since(period, row.starts_at, now) - used_total
    available = remaining + used_period
    return ClientCreditStatus(
        **base,
        period_start=start,
        period_end=end,
        carried=available - row.amount,
        available=available,
        used=used_period,
        remaining=remaining,
    )


async def statuses(
    db: AsyncSession, client_ids: Iterable[uuid.UUID] | None = None, now: datetime | None = None
) -> dict[uuid.UUID, ClientCreditStatus]:
    """Créditos y consumo de los clientes que los tienen (de `client_ids`, o de todos), sin mirar
    si la opción general está activada (ver `visible_statuses`)."""
    now = now or datetime.now(UTC)
    stmt = select(ClientCredit)
    if client_ids is not None:
        ids = list(client_ids)
        if not ids:
            return {}
        stmt = stmt.where(ClientCredit.client_id.in_(ids))
    rows = list((await db.scalars(stmt)).all())
    if not rows:
        return {}
    # Desde cuándo cuenta cada cliente: en total y en el periodo actual (en una bolsa, lo mismo).
    total_from: dict[uuid.UUID, datetime] = {}
    period_from: dict[uuid.UUID, datetime] = {}
    for row in rows:
        total_from[row.client_id] = row.starts_at
        if row.mode == CreditMode.PERIODIC and row.period:
            start, _ = period_bounds(CreditPeriod(row.period), now)
            period_from[row.client_id] = max(row.starts_at, start)
        else:
            period_from[row.client_id] = row.starts_at
    counts = await db.execute(
        select(
            Asset.client_id,
            func.count().filter(Asset.created_at >= case(total_from, value=Asset.client_id)),
            func.count().filter(Asset.created_at >= case(period_from, value=Asset.client_id)),
        )
        .where(Asset.client_id.in_(list(total_from)), Asset.credit_exempt.is_(false()))
        .group_by(Asset.client_id)
    )
    used = {client_id: (total, period) for client_id, total, period in counts.all()}
    return {
        row.client_id: _status(row, *used.get(row.client_id, (0, 0)), now=now) for row in rows
    }


async def enabled(db: AsyncSession) -> bool:
    return (await settings_service.get(db)).client_credits_enabled


async def visible_statuses(
    db: AsyncSession, client_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, ClientCreditStatus]:
    """Como `statuses`, pero vacío si la opción general está desactivada: lo que se muestra junto a
    los clientes."""
    if not await enabled(db):
        return {}
    return await statuses(db, client_ids)


def _defaults(raw: dict | None) -> CreditDefaults | None:
    if not raw:
        return None
    try:
        return CreditDefaults.model_validate(raw)
    except ValueError:
        return None


async def overview(db: AsyncSession) -> CreditOverview:
    """Configuración → Créditos: la opción general, la configuración general y todos los clientes
    con sus créditos (aunque la opción esté desactivada, para prepararlo antes de activarla)."""
    settings = await settings_service.get(db)
    clients = await client_service.list_clients(db)
    found = await statuses(db, [c.id for c, _ in clients])
    return CreditOverview(
        enabled=settings.client_credits_enabled,
        defaults=_defaults(settings.credit_defaults),
        clients=[
            ClientCreditRow(client_id=c.id, name=c.name, asset_count=n, credits=found.get(c.id))
            for c, n in clients
        ],
    )


async def update_settings(db: AsyncSession, data: CreditSettingsUpdate) -> None:
    """Opción general y, si se envía, la configuración general (`null` la borra)."""
    row = await settings_service.get(db)
    row.client_credits_enabled = data.enabled
    if "defaults" in data.model_fields_set:
        row.credit_defaults = data.defaults.model_dump(mode="json") if data.defaults else None
    await db.commit()


def _set_plan(
    row: ClientCredit | None,
    client_id: uuid.UUID,
    plan: CreditPlan,
    starts_at: datetime | None,
    now: datetime,
) -> ClientCredit:
    """Aplica un plan a la fila de un cliente (o la crea). Sin `starts_at`, se conserva el de antes
    salvo que cambie el tipo, el periodo o la acumulación: entonces cuenta desde `now`."""
    if row is None:
        return ClientCredit(
            client_id=client_id,
            mode=plan.mode.value,
            amount=plan.amount,
            period=plan.period.value if plan.period else None,
            carry_over=plan.carry_over,
            starts_at=starts_at or now,
        )
    period = plan.period.value if plan.period else None
    changed = (row.mode, row.period, row.carry_over) != (plan.mode.value, period, plan.carry_over)
    row.mode = plan.mode.value
    row.amount = plan.amount
    row.period = period
    row.carry_over = plan.carry_over
    row.starts_at = starts_at or (now if changed else row.starts_at)
    return row


async def set_client(
    db: AsyncSession, client_id: uuid.UUID, data: ClientCreditUpdate
) -> ClientCreditStatus:
    row = _set_plan(
        await db.get(ClientCredit, client_id), client_id, data, data.starts_at, datetime.now(UTC)
    )
    db.add(row)
    await db.commit()
    return (await statuses(db, [client_id]))[client_id]


async def remove_client(db: AsyncSession, client_id: uuid.UUID) -> None:
    """Quita los créditos de un cliente (sus activos se conservan, solo deja de contar)."""
    row = await db.get(ClientCredit, client_id)
    if row is not None:
        await db.delete(row)
        await db.commit()


async def apply_defaults(db: AsyncSession, only_missing: bool = False) -> int:
    """Aplica la configuración general guardada a todos los clientes (o solo a los que no tienen
    créditos). Devuelve a cuántos se aplicó."""
    defaults = _defaults((await settings_service.get(db)).credit_defaults)
    if defaults is None:
        raise ConflictError("Guarda antes la configuración general de créditos")
    existing = {r.client_id: r for r in (await db.scalars(select(ClientCredit))).all()}
    now = datetime.now(UTC)
    applied = 0
    for client_id in (await db.scalars(select(Client.id))).all():
        if only_missing and client_id in existing:
            continue
        db.add(_set_plan(existing.get(client_id), client_id, defaults, None, now))
        applied += 1
    await db.commit()
    return applied


async def on_client_created(db: AsyncSession, client_id: uuid.UUID) -> None:
    """Un cliente nuevo recibe la configuración general si la opción está activada y la
    configuración general lo indica (`apply_to_new`)."""
    settings = await settings_service.get(db)
    defaults = _defaults(settings.credit_defaults)
    if not settings.client_credits_enabled or defaults is None or not defaults.apply_to_new:
        return
    db.add(_set_plan(None, client_id, defaults, None, datetime.now(UTC)))
    await db.commit()
