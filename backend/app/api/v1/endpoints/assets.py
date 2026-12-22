import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import client_scope, require
from app.core.audit import note
from app.core.database import get_db
from app.core.permissions import Perm
from app.core.scope import ClientScope
from app.models.app_settings import ASSET_LIST_COLUMNS
from app.models.asset import Asset, AssetStatus, AssetType
from app.models.schedule import ScheduleStop
from app.models.user import User
from app.schemas.asset import (
    AssetCreate,
    AssetDomainLink,
    AssetPage,
    AssetPatch,
    AssetRead,
    AssetStatusChangeRead,
    AssetStatusUpdate,
    AssetSubdomains,
    WebUrlAsset,
)
from app.schemas.evidence import EVIDENCE_NOTE_MAX, EVIDENCE_TITLE_MAX, EvidenceRead
from app.schemas.ioc import IocSuggestion, IocSuggestionAccept, IocSuggestionAcceptResult
from app.schemas.schedule import AssetSchedulesResume, AssetSchedulesStop, AssetScheduleUpdate
from app.schemas.takedown import TakedownRoutes
from app.schemas.tool import AssetPropertyChangeRead, ToolRunCreate, ToolRunPage, ToolRunRead
from app.schemas.web_capture import WebCapturePage, WebCaptureRead, WebHostSummary
from app.services import (
    asset_export,
    asset_service,
    case_service,
    evidence_service,
    ioc_suggestion_service,
    legit_domain_service,
    schedule_service,
    takedown_service,
    tool_service,
    web_capture_service,
)
from app.services.exceptions import ConflictError

router = APIRouter()

CAN_WRITE = Depends(require(Perm.ASSET_WRITE))
CAN_RUN = Depends(require(Perm.TOOL_RUN))
CAN_RUN_DEP = [CAN_RUN]
CAN_MARK_IOC = [Depends(require(Perm.IOC_WRITE))]
# Clientes que ve el usuario. El activo de la ruta ya lo comprueba `ensure_visible` (router.py);
# esto es para listados, el cliente que se asigna y los enlaces a otros activos.
SCOPE = Depends(client_scope)


def _capture_read(capture: object, legit: list[str]) -> WebCaptureRead:
    """Captura para la API, con los dominios hermanos legítimos del certificado aparte."""
    read = WebCaptureRead.model_validate(capture)
    read.tls = legit_domain_service.filter_tls(read.tls, read.host, legit)
    return read


async def _get_asset_or_404(asset_id: uuid.UUID, db: AsyncSession) -> Asset:
    asset = await asset_service.get_asset(db, asset_id)
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")
    return asset


def asset_filters(
    client_id: uuid.UUID | None = None,
    unassigned: bool = Query(default=False, description="Solo activos sin cliente"),
    type: AssetType | None = None,
    # Alias: `status` ya es el módulo de códigos HTTP de FastAPI en este archivo.
    asset_status: str | None = Query(
        default=None,
        alias="status",
        max_length=200,
        description="Estados separados por comas (cualquiera de ellos)",
    ),
    q: str | None = Query(default=None, max_length=200),
    liveness: str | None = Query(
        default=None,
        pattern="^(" + "|".join(asset_service.LIVENESS_FILTERS) + ")$",
        description="Estado de vida (online, offline, unknown) o «unchecked» (sin comprobar)",
    ),
    sort: str = Query(
        default="created_at",
        pattern="^(" + "|".join(asset_service.SORT_COLUMNS) + ")$",
        description="Columna por la que ordenar",
    ),
    order: str = Query(default="desc", pattern="^(asc|desc)$"),
    scope: ClientScope = SCOPE,
) -> dict[str, Any]:
    """Filtros y orden de la lista de activos (los mismos en la lista y en la exportación)."""
    statuses: list[AssetStatus] | None = None
    if asset_status:
        names = [v.strip() for v in asset_status.split(",") if v.strip()]
        valid = {s.value for s in AssetStatus}
        unknown = [v for v in names if v not in valid]
        if unknown:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Estados no válidos: {', '.join(unknown)}",
            )
        statuses = [AssetStatus(v) for v in dict.fromkeys(names)] or None
    return {
        "client_id": client_id,
        "unassigned": unassigned,
        "type": type,
        "status": statuses,
        "q": q.strip() if q else None,
        "liveness": liveness,
        "sort": sort,
        "order": order,
        "scope": scope,
    }


@router.get("", response_model=AssetPage)
async def list_assets(
    filters: dict[str, Any] = Depends(asset_filters),
    limit: int = Query(default=500, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> AssetPage:
    total, assets = await asset_service.list_assets(db, limit=limit, offset=offset, **filters)
    return AssetPage(total=total, items=[AssetRead.model_validate(t) for t in assets])


# Antes que /{asset_id}: si no, «export» se tomaría por el id de un activo.
@router.get("/export")
async def export_assets(
    request: Request,
    filters: dict[str, Any] = Depends(asset_filters),
    columns: str | None = Query(
        default=None,
        max_length=500,
        description="Columnas separadas por comas (claves de ASSET_LIST_COLUMNS), en orden. "
        "Sin indicar, todas.",
    ),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """CSV (adjunto) de los activos con los filtros y el orden de la lista, con las columnas
    indicadas o con todas."""
    keys = [c.strip() for c in columns.split(",") if c.strip()] if columns else []
    unknown = [c for c in keys if c not in ASSET_LIST_COLUMNS]
    if unknown or len(set(keys)) != len(keys):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Columnas no válidas: {', '.join(unknown) or 'repetidas'}",
        )
    count, content = await asset_export.export_csv(db, keys or ASSET_LIST_COLUMNS, **filters)
    note(request, exported=count, columns=len(keys or ASSET_LIST_COLUMNS))
    filename = f"takedownhq-activos-{datetime.now(UTC):%Y%m%d-%H%M}.csv"
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# Permiso expreso del usuario para que las herramientas que lanza la acción y tocan al objetivo sin
# VPS salgan por la IP del servidor. Sin él, esas herramientas no se lanzan.
ALLOW_DIRECT = Query(
    default=False,
    description="Permitir que las herramientas automáticas que tocan al objetivo sin VPS salgan "
    "por la IP del servidor",
)


@router.post("", response_model=AssetRead, status_code=status.HTTP_201_CREATED)
async def create_asset(
    data: AssetCreate,
    allow_direct: bool = ALLOW_DIRECT,
    user: User = CAN_WRITE,
    scope: ClientScope = SCOPE,
    db: AsyncSession = Depends(get_db),
) -> AssetRead:
    try:
        asset = await asset_service.create_asset(
            db, data, allow_direct=allow_direct, actor=user, scope=scope
        )
    except ConflictError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from e
    return AssetRead.model_validate(asset)


@router.get("/{asset_id}", response_model=AssetRead)
async def get_asset(asset_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> AssetRead:
    return AssetRead.model_validate(await _get_asset_or_404(asset_id, db))


@router.patch("/{asset_id}", response_model=AssetRead)
async def patch_asset(
    asset_id: uuid.UUID,
    data: AssetPatch,
    user: User = CAN_WRITE,
    scope: ClientScope = SCOPE,
    db: AsyncSession = Depends(get_db),
) -> AssetRead:
    """Cambia el cliente, la naturaleza, las notas o la fecha de detección (solo los campos
    enviados). El resto de propiedades no se editan: el estado tiene su endpoint y las demás las
    rellenan herramientas."""
    asset = await _get_asset_or_404(asset_id, db)
    try:
        asset = await asset_service.patch_asset(db, asset, data, actor=user, scope=scope)
    except ConflictError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from e
    return AssetRead.model_validate(asset)


@router.post("/{asset_id}/status", response_model=AssetRead)
async def change_asset_status(
    asset_id: uuid.UUID,
    data: AssetStatusUpdate,
    allow_direct: bool = ALLOW_DIRECT,
    user: User = CAN_WRITE,
    db: AsyncSession = Depends(get_db),
) -> AssetRead:
    asset = await _get_asset_or_404(asset_id, db)
    try:
        asset = await asset_service.change_status(
            db, asset, data, allow_direct=allow_direct, actor=user
        )
    except ConflictError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from e
    return AssetRead.model_validate(asset)


@router.put(
    "/{asset_id}/schedules/{tool_key}",
    response_model=AssetRead,
    dependencies=CAN_RUN_DEP,
)
async def set_asset_schedule(
    asset_id: uuid.UUID,
    tool_key: str,
    data: AssetScheduleUpdate,
    allow_direct: bool = ALLOW_DIRECT,
    db: AsyncSession = Depends(get_db),
) -> AssetRead:
    """Periodicidad de una herramienta en este activo, con prioridad sobre los disparadores:
    cada N horas, desactivada, o según la configuración general (quita el ajuste). Si la herramienta
    toca al objetivo sin VPS, `allow_direct` es el permiso para salir por la IP del servidor."""
    asset = await _get_asset_or_404(asset_id, db)
    try:
        tool = tool_service.get_tool(tool_key)
    except tool_service.ToolNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Herramienta no encontrada") from e
    if asset.type not in tool.asset_types or tool.manual_only_for(asset.type):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"{tool.name} no admite ejecución periódica en este activo",
        )
    if data.mode == "inherit":
        await schedule_service.inherit(db, asset.id, tool_key)
    else:
        config = (await tool_service.get_configs(db))[tool_key]
        interval = data.interval_hours if data.mode == "interval" else None
        if interval:
            try:
                await tool_service.ensure_direct_allowed(db, tool, config)
            except tool_service.DirectEgressBlockedError as e:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from e
        direct = allow_direct and tool_service.goes_direct(tool, config)
        await schedule_service.set_on_asset(db, asset.id, tool_key, interval, direct)
    return AssetRead.model_validate(await _get_asset_or_404(asset_id, db))


@router.post(
    "/{asset_id}/schedules/stop",
    response_model=AssetRead,
    dependencies=CAN_RUN_DEP,
)
async def stop_asset_schedules(
    asset_id: uuid.UUID, data: AssetSchedulesStop, db: AsyncSession = Depends(get_db)
) -> AssetRead:
    """Apaga las periódicas en marcha del activo (todas o las de una herramienta) y cancela sus
    ejecuciones periódicas pendientes. `reason = closure` al pasar a un estado de cierre."""
    asset = await _get_asset_or_404(asset_id, db)
    await schedule_service.stop(db, [asset.id], ScheduleStop(data.reason), data.tool_key)
    await schedule_service.cancel_pending_runs(db, [asset.id], data.tool_key)
    await db.commit()
    return AssetRead.model_validate(await _get_asset_or_404(asset_id, db))


@router.post(
    "/{asset_id}/schedules/resume",
    response_model=AssetRead,
    dependencies=CAN_RUN_DEP,
)
async def resume_asset_schedules(
    asset_id: uuid.UUID, data: AssetSchedulesResume, db: AsyncSession = Depends(get_db)
) -> AssetRead:
    """Reanuda las periódicas apagadas del activo (todas o las de una herramienta): la siguiente
    ejecución, dentro de su intervalo."""
    asset = await _get_asset_or_404(asset_id, db)
    await schedule_service.resume(db, [asset.id], tool_key=data.tool_key)
    await db.commit()
    return AssetRead.model_validate(await _get_asset_or_404(asset_id, db))


@router.get("/{asset_id}/history", response_model=list[AssetStatusChangeRead])
async def list_asset_history(
    asset_id: uuid.UUID, db: AsyncSession = Depends(get_db)
) -> list[AssetStatusChangeRead]:
    await _get_asset_or_404(asset_id, db)
    changes = await asset_service.list_status_changes(db, asset_id)
    return [AssetStatusChangeRead.model_validate(c) for c in changes]


@router.get("/{asset_id}/takedown-routes", response_model=TakedownRoutes)
async def get_asset_takedown_routes(
    asset_id: uuid.UUID, scope: ClientScope = SCOPE, db: AsyncSession = Depends(get_db)
) -> TakedownRoutes:
    """Vías de takedown sugeridas, ordenadas por prioridad (se calculan al consultarlas)."""
    return await takedown_service.routes_for(db, await _get_asset_or_404(asset_id, db), scope)


@router.get("/{asset_id}/web-assets", response_model=list[WebUrlAsset])
async def list_asset_web_assets(
    asset_id: uuid.UUID, scope: ClientScope = SCOPE, db: AsyncSession = Depends(get_db)
) -> list[WebUrlAsset]:
    """Webs del activo (raíces de host y rutas descubiertas) ya registradas como activos URL."""
    return await asset_service.web_url_assets(db, await _get_asset_or_404(asset_id, db), scope)


@router.get("/{asset_id}/domain", response_model=AssetDomainLink)
async def get_asset_domain(
    asset_id: uuid.UUID, scope: ClientScope = SCOPE, db: AsyncSession = Depends(get_db)
) -> AssetDomainLink:
    """Dominios de una URL o de un dominio (host, intermedios ya registrados y dominio registrado) y
    si ya están registrados como activos."""
    asset = await _get_asset_or_404(asset_id, db)
    if asset.type not in (AssetType.URL, AssetType.DOMAIN):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "Solo para activos de tipo URL o dominio"
        )
    return await asset_service.domain_link(db, asset, scope)


@router.get("/{asset_id}/web-hosts", response_model=list[WebHostSummary])
async def list_asset_web_hosts(
    asset_id: uuid.UUID, db: AsyncSession = Depends(get_db)
) -> list[WebHostSummary]:
    """Hosts visitados por la herramienta «web»: última captura, nº de capturas y último cambio."""
    await _get_asset_or_404(asset_id, db)
    rows = await web_capture_service.hosts_summary(db, asset_id)
    legit = await legit_domain_service.domains(db)
    return [WebHostSummary.from_row(r, _capture_read(r["latest"], legit)) for r in rows]


@router.get("/{asset_id}/discovered-routes", response_model=list[WebCaptureRead])
async def list_asset_discovered_routes(
    asset_id: uuid.UUID, db: AsyncSession = Depends(get_db)
) -> list[WebCaptureRead]:
    """Rutas descubiertas por «dirbuster» (última por `(host, ruta)`), ordenadas por host y ruta.
    La UI las agrupa por host y las muestra anidadas bajo cada web del listado de Webs."""
    await _get_asset_or_404(asset_id, db)
    by_host = await web_capture_service.discovered_routes_by_host(db, asset_id)
    legit = await legit_domain_service.domains(db)
    return [
        _capture_read(cap, legit)
        for host in sorted(by_host)
        for cap in by_host[host]
    ]


@router.get("/{asset_id}/web-captures", response_model=WebCapturePage)
async def list_asset_web_captures(
    asset_id: uuid.UUID,
    host: str | None = Query(default=None, max_length=253),
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> WebCapturePage:
    """Historial de capturas (de la más reciente a la más antigua), opcionalmente de un host."""
    await _get_asset_or_404(asset_id, db)
    total, items = await web_capture_service.list_captures(
        db, asset_id, host=host, limit=limit, offset=offset
    )
    legit = await legit_domain_service.domains(db)
    return WebCapturePage(total=total, items=[_capture_read(c, legit) for c in items])


@router.get("/{asset_id}/subdomains", response_model=AssetSubdomains)
async def list_asset_subdomains(
    asset_id: uuid.UUID, db: AsyncSession = Depends(get_db)
) -> AssetSubdomains:
    """Listado de subdominios descubiertos (herramienta «subdomains»)."""
    asset = await _get_asset_or_404(asset_id, db)
    return AssetSubdomains(count=asset.subdomain_count, items=asset.subdomains or [])


@router.post(
    "/{asset_id}/tools/{tool_key}/runs",
    response_model=ToolRunRead,
    status_code=status.HTTP_202_ACCEPTED,
)
async def run_asset_tool(
    asset_id: uuid.UUID,
    tool_key: str,
    data: ToolRunCreate | None = None,
    user: User = CAN_RUN,
    db: AsyncSession = Depends(get_db),
) -> ToolRunRead:
    """Lanza manualmente una herramienta sobre el activo (se ejecuta en el worker). Algunas
    herramientas aceptan parámetros (p. ej. «dirbuster» en dominios: los host a recorrer)."""
    asset = await _get_asset_or_404(asset_id, db)
    try:
        run = await tool_service.run_manually(
            db, asset, tool_key, data.params if data else None, actor=user
        )
    except tool_service.ToolNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tool not found") from e
    except (tool_service.ToolNotApplicableError, tool_service.DirectEgressBlockedError) as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from e
    except tool_service.ToolParamsError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e)) from e
    return ToolRunRead.model_validate(run)


@router.get("/{asset_id}/tool-runs", response_model=ToolRunPage)
async def list_asset_tool_runs(
    asset_id: uuid.UUID,
    tool_key: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> ToolRunPage:
    """Ejecuciones de herramientas sobre el activo, de la más reciente a la más antigua."""
    await _get_asset_or_404(asset_id, db)
    total, runs = await tool_service.list_runs(
        db, asset_id, tool_key=tool_key, limit=limit, offset=offset
    )
    return ToolRunPage(total=total, items=[ToolRunRead.model_validate(r) for r in runs])


@router.get("/{asset_id}/property-changes", response_model=list[AssetPropertyChangeRead])
async def list_asset_property_changes(
    asset_id: uuid.UUID, db: AsyncSession = Depends(get_db)
) -> list[AssetPropertyChangeRead]:
    """Log de propiedades del activo modificadas por herramientas."""
    await _get_asset_or_404(asset_id, db)
    changes = await tool_service.list_property_changes(db, asset_id)
    return [AssetPropertyChangeRead.model_validate(c) for c in changes]


@router.get("/{asset_id}/evidence", response_model=list[EvidenceRead])
async def list_asset_evidence(
    asset_id: uuid.UUID, db: AsyncSession = Depends(get_db)
) -> list[EvidenceRead]:
    """Evidencias del activo, de la más reciente a la más antigua."""
    await _get_asset_or_404(asset_id, db)
    items = await evidence_service.list_evidence(db, asset_id)
    return [EvidenceRead.model_validate(e) for e in items]


@router.post(
    "/{asset_id}/evidence", response_model=EvidenceRead, status_code=status.HTTP_201_CREATED
)
async def upload_asset_evidence(
    asset_id: uuid.UUID,
    file: UploadFile = File(...),
    title: str = Form(..., min_length=1, max_length=EVIDENCE_TITLE_MAX),
    note: str | None = Form(default=None, max_length=EVIDENCE_NOTE_MAX),
    case_id: uuid.UUID | None = Form(default=None),
    user: User = CAN_WRITE,
    db: AsyncSession = Depends(get_db),
) -> EvidenceRead:
    """Sube un fichero de evidencia (multipart) con título y nota opcional, a un caso del activo
    (`case_id`) o, sin él, al activo."""
    await _get_asset_or_404(asset_id, db)
    if case_id is not None:
        try:
            await case_service.check_upload_case(db, asset_id, case_id)
        except case_service.CaseNotFoundError as e:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from e
    if not title.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="El título es obligatorio"
        )
    try:
        evidence = await evidence_service.create_evidence(
            db, asset_id, file, title, note, actor=user, case_id=case_id
        )
    except evidence_service.EvidenceTooLargeError as e:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail=str(e)
        ) from e
    except evidence_service.EmptyEvidenceError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e)) from e
    return EvidenceRead.model_validate(evidence)


@router.get("/{asset_id}/ioc-suggestions", response_model=list[IocSuggestion])
async def list_ioc_suggestions(
    asset_id: uuid.UUID, db: AsyncSession = Depends(get_db)
) -> list[IocSuggestion]:
    """IOCs propuestos: lo que han encontrado las herramientas y aún no está marcado."""
    asset = await _get_asset_or_404(asset_id, db)
    return await ioc_suggestion_service.suggestions(db, asset)


@router.post(
    "/{asset_id}/ioc-suggestions/accept",
    response_model=IocSuggestionAcceptResult,
    dependencies=CAN_MARK_IOC,
)
async def accept_ioc_suggestions(
    asset_id: uuid.UUID, data: IocSuggestionAccept, db: AsyncSession = Depends(get_db)
) -> IocSuggestionAcceptResult:
    """Marca como IOC las propuestas indicadas (o todas), con su herramienta de origen."""
    asset = await _get_asset_or_404(asset_id, db)
    keys = None if data.items is None else {(k.type.value, k.value) for k in data.items}
    marked = await ioc_suggestion_service.accept(db, asset, keys)
    return IocSuggestionAcceptResult(marked=marked)
