import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.asset import Asset, AssetStatus
from app.models.asset_property_change import AssetPropertyChange
from app.models.tool import ToolConfig, ToolRun, ToolRunStatus, ToolTrigger
from app.schemas.tool import ToolConfigUpdate
from app.tools import TOOLS, Tool
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)

# Máximo de ejecuciones periódicas que se encolan por herramienta en cada pasada del planificador.
SCHEDULE_BATCH = 500


class ToolNotFoundError(Exception):
    pass


class ToolNotApplicableError(Exception):
    pass


class ToolSettingsError(ValueError):
    pass


async def get_configs(db: AsyncSession) -> dict[str, ToolConfig]:
    """Configuración de cada herramienta del catálogo; crea con valores por defecto las que falten."""
    result = await db.execute(select(ToolConfig))
    configs = {c.tool_key: c for c in result.scalars().all()}
    missing = [tool for key, tool in TOOLS.items() if key not in configs]
    for tool in missing:
        d = tool.default_config
        config = ToolConfig(
            tool_key=tool.key,
            enabled=d.enabled,
            trigger_on_create=d.trigger_on_create,
            trigger_statuses=[s.value for s in d.trigger_statuses],
            schedule_interval_hours=d.schedule_interval_hours,
        )
        db.add(config)
        configs[tool.key] = config
    if missing:
        await db.commit()
    return configs


def get_tool(key: str) -> Tool:
    tool = TOOLS.get(key)
    if tool is None:
        raise ToolNotFoundError(key)
    return tool


async def update_config(db: AsyncSession, key: str, data: ToolConfigUpdate) -> ToolConfig:
    get_tool(key)
    config = (await get_configs(db))[key]
    config.enabled = data.enabled
    config.trigger_on_create = data.trigger_on_create
    config.trigger_statuses = [s.value for s in data.trigger_statuses]
    config.schedule_interval_hours = data.schedule_interval_hours
    config.settings = _validated_settings(get_tool(key), data.settings)
    await db.commit()
    await db.refresh(config)
    return config


def _validated_settings(tool: Tool, values: dict[str, int]) -> dict[str, int]:
    schema = {s.key: s for s in tool.settings_schema}
    unknown = set(values) - set(schema)
    if unknown:
        raise ToolSettingsError(f"Parámetros desconocidos: {', '.join(sorted(unknown))}")
    for key, value in values.items():
        s = schema[key]
        if not s.minimum <= value <= s.maximum:
            raise ToolSettingsError(f"«{s.label}» debe estar entre {s.minimum} y {s.maximum}")
    return tool.resolve_settings(values)


async def dispatch(
    db: AsyncSession, asset: Asset, trigger: ToolTrigger, status: AssetStatus | None = None
) -> list[ToolRun]:
    """Lanza las herramientas activas cuyo disparador coincide (alta o cambio a `status`)."""
    configs = await get_configs(db)
    keys = []
    for key, tool in TOOLS.items():
        config = configs[key]
        if not config.enabled or asset.type not in tool.asset_types:
            continue
        if trigger == ToolTrigger.ON_CREATE and config.trigger_on_create:
            keys.append(key)
        elif (
            trigger == ToolTrigger.ON_STATUS_CHANGE
            and status is not None
            and status.value in config.trigger_statuses
        ):
            keys.append(key)
    return await _create_runs(db, [(key, asset.id) for key in keys], trigger)


async def run_manually(db: AsyncSession, asset: Asset, key: str) -> ToolRun:
    tool = get_tool(key)
    if asset.type not in tool.asset_types:
        raise ToolNotApplicableError(f"{tool.name} no aplica a activos de tipo {asset.type.value}")
    (run,) = await _create_runs(db, [(key, asset.id)], ToolTrigger.MANUAL)
    return run


async def schedule_due(db: AsyncSession) -> int:
    """Encola las ejecuciones periódicas vencidas. Lo llama Celery Beat cada pocos minutos."""
    configs = await get_configs(db)
    total = 0
    for key, tool in TOOLS.items():
        config = configs[key]
        if not config.enabled or not config.schedule_interval_hours:
            continue
        since = datetime.now(UTC) - timedelta(hours=config.schedule_interval_hours)
        # Sin ejecución en curso ni reciente (de cualquier disparador) para esta herramienta.
        busy_or_recent = exists().where(
            ToolRun.asset_id == Asset.id,
            ToolRun.tool_key == key,
            or_(
                ToolRun.status.in_([ToolRunStatus.PENDING, ToolRunStatus.RUNNING]),
                ToolRun.created_at > since,
            ),
        )
        result = await db.execute(
            select(Asset.id)
            .where(
                and_(
                    Asset.type.in_(tool.asset_types),
                    Asset.status != AssetStatus.DISCARDED,
                    ~busy_or_recent,
                )
            )
            .limit(SCHEDULE_BATCH)
        )
        asset_ids = list(result.scalars().all())
        runs = await _create_runs(db, [(key, a) for a in asset_ids], ToolTrigger.SCHEDULED)
        total += len(runs)
    return total


async def list_runs(
    db: AsyncSession,
    asset_id: uuid.UUID,
    *,
    tool_key: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[int, list[ToolRun]]:
    """Ejecuciones del activo (de la más reciente a la más antigua) y su total."""
    conditions = [ToolRun.asset_id == asset_id]
    if tool_key is not None:
        conditions.append(ToolRun.tool_key == tool_key)
    total = await db.scalar(select(func.count()).select_from(ToolRun).where(*conditions)) or 0
    result = await db.execute(
        select(ToolRun)
        .where(*conditions)
        .order_by(ToolRun.created_at.desc(), ToolRun.id)
        .limit(limit)
        .offset(offset)
    )
    return total, list(result.scalars().all())


async def list_property_changes(db: AsyncSession, asset_id: uuid.UUID) -> list[AssetPropertyChange]:
    result = await db.execute(
        select(AssetPropertyChange)
        .where(AssetPropertyChange.asset_id == asset_id)
        .order_by(AssetPropertyChange.changed_at.desc())
    )
    return list(result.scalars().all())


async def _create_runs(
    db: AsyncSession, targets: list[tuple[str, uuid.UUID]], trigger: ToolTrigger
) -> list[ToolRun]:
    if not targets:
        return []
    runs = [ToolRun(tool_key=key, asset_id=asset_id, trigger=trigger) for key, asset_id in targets]
    db.add_all(runs)
    await db.commit()
    for run in runs:
        try:
            celery_app.send_task("tools.run", args=[str(run.id)])
        except Exception as e:  # Redis caído: que no falle la operación que disparó la herramienta.
            logger.exception("No se pudo encolar la ejecución %s", run.id)
            run.status = ToolRunStatus.FAILED
            run.error = f"No se pudo encolar la ejecución: {e}"
            run.finished_at = datetime.now(UTC)
    await db.commit()
    for run in runs:
        await db.refresh(run)
    return runs
