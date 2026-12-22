import logging
import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.asset import Asset, AssetStatus, AssetType
from app.models.asset_property_change import AssetPropertyChange
from app.models.schedule import ScheduleStop
from app.models.tool import ToolConfig, ToolRun, ToolRunStatus, ToolTrigger, ToolWordlist
from app.models.user import User, actor_fields
from app.schemas.tool import ToolConfigUpdate
from app.services import schedule_service, settings_service, web_capture_service
from app.tools import TOOLS, Tool
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)

# Máximo de ejecuciones periódicas que se encolan en cada pasada del planificador.
SCHEDULE_BATCH = 500
# Una periódica vencida que no se lanza (en pausa u ocupada) se vuelve a mirar como mucho tras este
# tiempo. Si no se adelantara, las que no se pueden lanzar ocuparían el lote para siempre.
SCHEDULE_RETRY = timedelta(hours=1)
# Ejecuciones pendientes que, pasado este tiempo, se dan por perdidas. Holgado: con muchos activos,
# la cola de periódicas puede tardar horas en vaciarse.
STALE_PENDING = timedelta(hours=12)


class ToolNotFoundError(Exception):
    pass


class ToolNotApplicableError(Exception):
    pass


class ToolSettingsError(ValueError):
    pass


class ToolParamsError(ValueError):
    pass


class DirectEgressBlockedError(Exception):
    """La herramienta saldría por la IP del servidor y la configuración general no lo permite."""


DIRECT_EGRESS_BLOCKED = (
    "La salida por la IP del servidor está desactivada en Configuración → General: {tool} solo "
    "puede salir por el VPS (activa «Salir por el VPS» en su configuración)."
)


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
            create_interval_hours=d.create_interval_hours,
            status_intervals={s.value: h for s, h in d.status_intervals},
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
    # Modo de cada disparador: solo cuenta si el disparador está activo.
    config.create_interval_hours = data.create_interval_hours if data.trigger_on_create else None
    config.status_intervals = {
        s.value: h for s, h in data.status_intervals.items() if s in data.trigger_statuses
    }
    config.settings = _validated_settings(get_tool(key), data.settings)
    if data.use_vps and not get_tool(key).supports_vps:
        raise ToolSettingsError("Esta herramienta no toca al objetivo: no puede salir por el VPS")
    config.use_vps = data.use_vps
    # El permiso solo tiene sentido en las que tocan al objetivo.
    config.allow_direct = data.allow_direct and get_tool(key).supports_vps
    # Solo cuenta en las que visitan al objetivo con los user agents de la rotación.
    config.ua_rotation = data.ua_rotation or not get_tool(key).needs_user_agents
    await db.commit()
    await db.refresh(config)
    return config


def goes_direct(tool: Tool, config: ToolConfig) -> bool:
    """Toca al objetivo y sale por la IP del servidor (no usa el VPS)."""
    return tool.supports_vps and not config.use_vps


def auto_allowed(
    tool: Tool, config: ToolConfig, allow_direct: bool = False, direct_egress: bool = True
) -> bool:
    """Puede lanzarse sin que nadie pulse «Ejecutar»: no toca al objetivo, sale por el VPS (si este
    cae, la ejecución falla) o hay permiso expreso para salir por la IP del servidor, de la
    herramienta (`config.allow_direct`) o de esta acción del usuario (`allow_direct`). Si la
    configuración general no permite salir por la IP del servidor (`direct_egress`), ningún permiso
    vale."""
    if not goes_direct(tool, config):
        return True
    return direct_egress and (config.allow_direct or allow_direct)


async def ensure_direct_allowed(db: AsyncSession, tool: Tool, config: ToolConfig) -> None:
    """Rechaza una acción que saldría por la IP del servidor si la configuración general no lo
    permite (`AppSettings.allow_direct_egress`)."""
    if goes_direct(tool, config) and not await settings_service.direct_egress_allowed(db):
        raise DirectEgressBlockedError(DIRECT_EGRESS_BLOCKED.format(tool=f"«{tool.name}»"))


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


# Diccionario editable de una herramienta (hoy solo «dirbuster»).
WORDLIST_MAX_LINES = 10000
WORDLIST_MAX_BYTES = 1_000_000


async def get_wordlist(db: AsyncSession, key: str) -> ToolWordlist | None:
    get_tool(key)
    return await db.get(ToolWordlist, key)


async def set_wordlist(
    db: AsyncSession, key: str, filename: str, raw: str
) -> ToolWordlist:
    """Reemplaza por completo el diccionario de la herramienta con el fichero subido."""
    tool = get_tool(key)
    if not tool.needs_wordlist:
        raise ToolParamsError(f"{tool.name} no usa diccionario")
    if len(raw.encode("utf-8", "ignore")) > WORDLIST_MAX_BYTES:
        raise ToolParamsError("El fichero es demasiado grande (máx. 1 MB)")
    # Una ruta por línea; se ignoran líneas vacías y comentarios (#).
    seen: dict[str, None] = {}
    for line in raw.splitlines():
        entry = line.strip()
        if entry and not entry.startswith("#"):
            seen.setdefault(entry, None)
    cleaned = list(seen)[:WORDLIST_MAX_LINES]
    if not cleaned:
        raise ToolParamsError(f"La lista no tiene ninguna línea válida ({tool.wordlist_noun})")
    content = "\n".join(cleaned)
    wordlist = await db.get(ToolWordlist, key)
    if wordlist is None:
        wordlist = ToolWordlist(tool_key=key)
        db.add(wordlist)
    wordlist.filename = filename[:255] or "diccionario.txt"
    wordlist.content = content
    wordlist.line_count = len(cleaned)
    await db.commit()
    await db.refresh(wordlist)
    return wordlist


async def dispatch(
    db: AsyncSession,
    asset: Asset,
    trigger: ToolTrigger,
    status: AssetStatus | None = None,
    allow_direct: bool = False,
) -> list[ToolRun]:
    """Lanza las herramientas activas cuyo disparador coincide (alta o cambio a `status`) y, si el
    disparador está en modo periódico, arranca (o sustituye) su periódica en el activo, salvo que el
    usuario haya fijado la periodicidad en el activo. Las que tocan al objetivo sin VPS solo con
    permiso expreso (`auto_allowed`): `allow_direct` es el del usuario para esta acción (lo pide la
    UI al dar de alta o cambiar de estado) y queda guardado en la periódica.

    Un cambio de estado reanuda además las periódicas que apagó la medida de N días sin cambios
    (`schedule_inactivity_days`)."""
    configs = await get_configs(db)
    direct_egress = await settings_service.direct_egress_allowed(db)
    if trigger == ToolTrigger.ON_STATUS_CHANGE:
        await schedule_service.resume(db, [asset.id], [ScheduleStop.INACTIVITY])
    keys = []
    for key, tool in TOOLS.items():
        config = configs[key]
        if (
            not config.enabled
            or asset.type not in tool.asset_types
            or tool.manual_only_for(asset.type)
            or not auto_allowed(tool, config, allow_direct, direct_egress)
        ):
            continue
        if trigger == ToolTrigger.ON_CREATE and config.trigger_on_create:
            label, interval = schedule_service.TRIGGER_CREATE, config.create_interval_hours
        elif (
            trigger == ToolTrigger.ON_STATUS_CHANGE
            and status is not None
            and status.value in config.trigger_statuses
        ):
            label, interval = status.value, (config.status_intervals or {}).get(status.value)
        else:
            continue
        keys.append(key)
        if interval:
            await schedule_service.start_from_trigger(
                db, asset.id, key, interval, label, allow_direct and goes_direct(tool, config)
            )
    if not keys:
        await db.commit()  # Periódicas reanudadas (si las hubo).
    return await _create_runs(db, [(key, asset.id) for key in keys], trigger)


async def run_manually(
    db: AsyncSession,
    asset: Asset,
    key: str,
    params: dict | None = None,
    actor: User | None = None,
) -> ToolRun:
    tool = get_tool(key)
    if asset.type not in tool.asset_types:
        raise ToolNotApplicableError(f"{tool.name} no aplica a activos de tipo {asset.type.value}")
    await ensure_direct_allowed(db, tool, (await get_configs(db))[key])
    stored = await _resolve_run_params(db, asset, key, params or {})
    # Rotación de user agents elegida por el analista (si no, la de la configuración).
    rotation = (params or {}).get("ua_rotation")
    if tool.needs_user_agents and isinstance(rotation, bool):
        stored = {**(stored or {}), "ua_rotation": rotation}
    (run,) = await _create_runs(
        db, [(key, asset.id)], ToolTrigger.MANUAL, params=stored, actor=actor
    )
    return run


async def _resolve_run_params(
    db: AsyncSession, asset: Asset, key: str, params: dict
) -> dict | None:
    """Valida y normaliza los parámetros de una ejecución manual. Hoy solo «dirbuster»:
    - en URLs, el objetivo es la propia URL;
    - en dominios, el analista elige entre las webs ya identificadas (host alcanzables)."""
    if key != "dirbuster":
        return None
    # Captura bajo demanda de una ruta ya descubierta: su host debe ser una web del activo (una web
    # identificada, un host con rutas ya descubiertas, o —en URLs— el host de la propia URL).
    capture_url = params.get("capture_url")
    if capture_url:
        host = (urlsplit(str(capture_url)).hostname or "").lower().strip(".")
        rows = await web_capture_service.hosts_summary(db, asset.id)
        routes = await web_capture_service.discovered_routes_by_host(db, asset.id)
        hosts = {r["latest"].host for r in rows} | set(routes)
        if asset.type == AssetType.URL:
            hosts.add((urlsplit(asset.value).hostname or "").lower().strip("."))
        if host not in hosts:
            raise ToolParamsError("La ruta no pertenece a ninguna web del activo")
        return {"capture_url": str(capture_url)}
    if asset.type == AssetType.URL:
        return {"targets": [asset.value]}
    requested = [str(t).lower().strip(".") for t in (params.get("targets") or []) if t]
    if not requested:
        raise ToolParamsError("Elige al menos una web identificada sobre la que buscar rutas")
    rows = await web_capture_service.hosts_summary(db, asset.id)
    identified = {r["latest"].host for r in rows if r["latest"].reachable}
    invalid = [t for t in requested if t not in identified]
    if invalid:
        raise ToolParamsError(
            "Solo se puede buscar rutas sobre webs identificadas. No válidas: "
            + ", ".join(invalid)
        )
    return {"targets": sorted(set(requested))}


async def schedule_due(db: AsyncSession) -> int:
    """Encola las periódicas vencidas (asset_tool_schedules). Lo llama Celery Beat cada pocos
    minutos. Antes aplica la medida de seguridad: apaga las de activos sin cambio de estado en N
    días (`schedule_inactivity_days`). No lanza una periódica si la herramienta está inactiva o ya
    no aplica, si el activo está descartado, si hay una ejecución suya en cola o en curso o si
    saldría por la IP del servidor sin permiso (de la herramienta o el que se dio al arrancarla) o
    con la salida por la IP del servidor desactivada en la configuración general;
    esas se vuelven a mirar tras SCHEDULE_RETRY, para que no ocupen el lote de las que sí se
    pueden lanzar."""
    now = datetime.now(UTC)
    await schedule_service.stop_inactive(db, now)
    configs = await get_configs(db)
    direct_egress = await settings_service.direct_egress_allowed(db)
    rows = await schedule_service.due(db, now, SCHEDULE_BATCH)
    busy = set(
        (
            await db.execute(
                select(ToolRun.asset_id, ToolRun.tool_key).where(
                    ToolRun.asset_id.in_({asset.id for _, asset in rows}),
                    ToolRun.status.in_([ToolRunStatus.PENDING, ToolRunStatus.RUNNING]),
                )
            )
        ).all()
    )
    targets: list[tuple[str, uuid.UUID]] = []
    for row, asset in rows:
        tool, config = TOOLS.get(row.tool_key), configs.get(row.tool_key)
        if (
            tool is None
            or config is None
            or not config.enabled
            or asset.type not in tool.asset_types
            or tool.manual_only_for(asset.type)
            or not auto_allowed(tool, config, row.allow_direct, direct_egress)
            or (asset.id, row.tool_key) in busy
        ):
            row.next_run_at = now + min(timedelta(hours=row.interval_hours or 0), SCHEDULE_RETRY)
            continue
        row.next_run_at = now + timedelta(hours=row.interval_hours or 0)
        targets.append((row.tool_key, asset.id))
    await db.commit()
    runs = await _create_runs(db, targets, ToolTrigger.SCHEDULED)
    return len(runs)


async def reap_orphaned_runs(
    db: AsyncSession, active_run_ids: set[uuid.UUID] | None, checked_at: datetime
) -> int:
    """Cierra como fallidas las ejecuciones huérfanas. Si no, quedarían «en curso» para siempre y
    `schedule_due` dejaría de programar esa herramienta en el activo:
    - en curso que ningún worker está ejecutando (el worker se reinició o se cayó a mitad). Solo si
      se pudo preguntar a los workers (`active_run_ids` no es None) y si empezaron antes de
      preguntarles (`checked_at`): las posteriores aún no podían aparecer como activas;
    - pendientes desde hace más de STALE_PENDING: su mensaje se perdió (p. ej. Redis se reinició).
    """
    now = datetime.now(UTC)
    total = 0
    if active_run_ids is not None:
        result = await db.execute(
            update(ToolRun)
            .where(
                ToolRun.status == ToolRunStatus.RUNNING,
                ToolRun.started_at < checked_at,
                ToolRun.id.not_in(active_run_ids),
            )
            .values(
                status=ToolRunStatus.FAILED,
                error="Ejecución interrumpida: el worker se detuvo antes de terminarla",
                finished_at=now,
            )
        )
        total += result.rowcount
    result = await db.execute(
        update(ToolRun)
        .where(
            ToolRun.status == ToolRunStatus.PENDING,
            ToolRun.created_at < now - STALE_PENDING,
        )
        .values(
            status=ToolRunStatus.FAILED,
            error="La ejecución no llegó a empezar: se perdió en la cola",
            finished_at=now,
        )
    )
    total += result.rowcount
    await db.commit()
    if total:
        logger.warning("Cerradas %d ejecuciones huérfanas", total)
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
    db: AsyncSession,
    targets: list[tuple[str, uuid.UUID]],
    trigger: ToolTrigger,
    params: dict | None = None,
    actor: User | None = None,
) -> list[ToolRun]:
    if not targets:
        return []
    runs = [
        ToolRun(
            tool_key=key, asset_id=asset_id, trigger=trigger, params=params, **actor_fields(actor)
        )
        for key, asset_id in targets
    ]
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
