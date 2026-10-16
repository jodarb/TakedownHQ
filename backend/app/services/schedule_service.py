"""Periódicas por activo y herramienta (asset_tool_schedules).

- Un disparador en modo periódico (alta o cambio de estado, `ToolConfig.create_interval_hours` /
  `status_intervals`) arranca la periódica en el activo; el disparador más reciente sustituye al
  anterior. Si el usuario fijó la periodicidad en el activo (`source = asset`), esa manda y los
  disparadores no la tocan.
- Una vez en marcha no se apaga sola, salvo la medida de seguridad: N días sin cambio de estado
  (desde el último cambio o desde que arrancó). El siguiente cambio de estado la reanuda.
- Se apaga a mano (desde el activo, «Quitar periódicas» en la lista) o al pasar a un estado de
  cierre si el usuario lo acepta.

No importa de tool_service (que sí usa este módulo): solo toca las filas de periódicas.
"""

import uuid
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.asset import Asset, AssetStatus
from app.models.schedule import AssetToolSchedule, ScheduleSource, ScheduleStop
from app.models.tool import ToolRun, ToolRunStatus, ToolTrigger
from app.services import settings_service

# La medida de seguridad (sin cambio de estado en N días, las periódicas del activo se apagan) se
# configura en Configuración → General (`AppSettings.schedule_inactivity_days`, 30 por defecto).
# Estados de cierre: al pasar a ellos se pregunta si apagar las periódicas del activo.
CLOSURE_STATUSES = frozenset({AssetStatus.TAKEN_DOWN, AssetStatus.DISCARDED})
# Disparador del alta (en `AssetToolSchedule.trigger`); los de estado guardan el valor del estado.
TRIGGER_CREATE = "create"


def _now() -> datetime:
    return datetime.now(UTC)


async def get(db: AsyncSession, asset_id: uuid.UUID, tool_key: str) -> AssetToolSchedule | None:
    return await db.scalar(
        select(AssetToolSchedule)
        .where(AssetToolSchedule.asset_id == asset_id, AssetToolSchedule.tool_key == tool_key)
        # Siempre lo de la BD: las actualizaciones en bloque no refrescan los objetos cargados.
        .execution_options(populate_existing=True)
    )


def _start(row: AssetToolSchedule, interval: int | None, allow_direct: bool, now: datetime) -> None:
    row.interval_hours = interval
    row.allow_direct = allow_direct
    row.started_at = now if interval else None
    # La primera ejecución la lanza el propio disparador (o la ejecución manual): la siguiente,
    # dentro de un intervalo.
    row.next_run_at = now + timedelta(hours=interval) if interval else None
    row.stopped_at = None
    row.stopped_reason = None


async def start_from_trigger(
    db: AsyncSession,
    asset_id: uuid.UUID,
    tool_key: str,
    interval: int,
    trigger: str,
    allow_direct: bool,
) -> AssetToolSchedule | None:
    """Arranca (o sustituye) la periódica que pide un disparador. No hace nada si el usuario fijó
    la periodicidad en el activo. No hace commit."""
    row = await get(db, asset_id, tool_key)
    if row is not None and row.source == ScheduleSource.ASSET:
        return None
    if row is None:
        row = AssetToolSchedule(asset_id=asset_id, tool_key=tool_key, source=ScheduleSource.TRIGGER)
        db.add(row)
    row.trigger = trigger
    _start(row, interval, allow_direct, _now())
    return row


async def set_on_asset(
    db: AsyncSession,
    asset_id: uuid.UUID,
    tool_key: str,
    interval: int | None,
    allow_direct: bool,
) -> AssetToolSchedule:
    """Periodicidad fijada en el activo (prioridad sobre los disparadores). `interval` nulo =
    desactivada en este activo."""
    row = await get(db, asset_id, tool_key)
    if row is None:
        row = AssetToolSchedule(asset_id=asset_id, tool_key=tool_key, source=ScheduleSource.ASSET)
        db.add(row)
    row.source = ScheduleSource.ASSET
    row.trigger = None
    _start(row, interval, allow_direct, _now())
    await db.commit()
    return row


async def inherit(db: AsyncSession, asset_id: uuid.UUID, tool_key: str) -> None:
    """Quita el ajuste del activo: vuelve a mandar la configuración general (los disparadores)."""
    row = await get(db, asset_id, tool_key)
    if row is not None and row.source == ScheduleSource.ASSET:
        await db.delete(row)
        await db.commit()


async def stop(
    db: AsyncSession,
    asset_ids: Iterable[uuid.UUID],
    reason: ScheduleStop,
    tool_key: str | None = None,
) -> int:
    """Apaga las periódicas en marcha de los activos. No hace commit."""
    conditions = [
        AssetToolSchedule.asset_id.in_(list(asset_ids)),
        AssetToolSchedule.interval_hours.is_not(None),
        AssetToolSchedule.stopped_at.is_(None),
    ]
    if tool_key is not None:
        conditions.append(AssetToolSchedule.tool_key == tool_key)
    result = await db.execute(
        update(AssetToolSchedule)
        .where(*conditions)
        .values(stopped_at=_now(), stopped_reason=reason, next_run_at=None)
    )
    return result.rowcount


async def cancel_pending_runs(
    db: AsyncSession, asset_ids: Iterable[uuid.UUID], tool_key: str | None = None
) -> int:
    """Cancela las ejecuciones periódicas en cola que aún no han empezado (al apagar periódicas).
    No hace commit."""
    conditions = [
        ToolRun.asset_id.in_(list(asset_ids)),
        ToolRun.trigger == ToolTrigger.SCHEDULED,
        ToolRun.status == ToolRunStatus.PENDING,
    ]
    if tool_key is not None:
        conditions.append(ToolRun.tool_key == tool_key)
    result = await db.execute(
        update(ToolRun)
        .where(*conditions)
        .values(
            status=ToolRunStatus.FAILED,
            error="Cancelada: se apagó la periódica en el activo",
            finished_at=func.now(),
        )
    )
    return result.rowcount


async def resume(
    db: AsyncSession,
    asset_ids: Iterable[uuid.UUID],
    reasons: Iterable[ScheduleStop] | None = None,
    tool_key: str | None = None,
) -> int:
    """Reanuda las periódicas apagadas (todas o solo las apagadas por `reasons`): la siguiente
    ejecución, dentro de un intervalo. No hace commit."""
    conditions = [
        AssetToolSchedule.asset_id.in_(list(asset_ids)),
        AssetToolSchedule.interval_hours.is_not(None),
        AssetToolSchedule.stopped_at.is_not(None),
    ]
    if reasons is not None:
        conditions.append(AssetToolSchedule.stopped_reason.in_(list(reasons)))
    if tool_key is not None:
        conditions.append(AssetToolSchedule.tool_key == tool_key)
    now = _now()
    result = await db.execute(
        update(AssetToolSchedule)
        .where(*conditions)
        .values(
            stopped_at=None,
            stopped_reason=None,
            started_at=now,
            next_run_at=now + func.make_interval(0, 0, 0, 0, AssetToolSchedule.interval_hours),
        )
    )
    return result.rowcount


async def stop_inactive(db: AsyncSession, now: datetime | None = None) -> int:
    """Medida de seguridad: apaga las periódicas de los activos sin cambio de estado en los días
    de la configuración general (desde el último cambio o desde que arrancó la periódica, lo más
    reciente). No hace commit."""
    limit = (now or _now()) - await settings_service.schedule_inactivity(db)
    stale = (
        select(AssetToolSchedule.id)
        .join(Asset, Asset.id == AssetToolSchedule.asset_id)
        .where(
            AssetToolSchedule.interval_hours.is_not(None),
            AssetToolSchedule.stopped_at.is_(None),
            Asset.status_changed_at < limit,
            or_(AssetToolSchedule.started_at.is_(None), AssetToolSchedule.started_at < limit),
        )
    )
    result = await db.execute(
        update(AssetToolSchedule)
        .where(AssetToolSchedule.id.in_(stale))
        .values(stopped_at=now or _now(), stopped_reason=ScheduleStop.INACTIVITY, next_run_at=None)
    )
    return result.rowcount


async def due(
    db: AsyncSession, now: datetime, limit: int
) -> list[tuple[AssetToolSchedule, Asset]]:
    """Periódicas en marcha con la ejecución vencida, de activos no descartados."""
    result = await db.execute(
        select(AssetToolSchedule, Asset)
        .join(Asset, Asset.id == AssetToolSchedule.asset_id)
        .where(
            and_(
                AssetToolSchedule.interval_hours.is_not(None),
                AssetToolSchedule.stopped_at.is_(None),
                AssetToolSchedule.next_run_at <= now,
                Asset.status != AssetStatus.DISCARDED,
            )
        )
        .order_by(AssetToolSchedule.next_run_at)
        .limit(limit)
    )
    return [(row, asset) for row, asset in result.all()]
