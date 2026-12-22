"""Acciones en masa sobre activos. Reutilizan la lógica de un activo (historial, disparadores,
validaciones) y siguen con el resto si uno falla: el resultado dice qué se aplicó y qué no."""

import logging
import shutil
import uuid
from datetime import UTC, datetime

from fastapi import UploadFile
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core.scope import FULL, ClientScope
from app.models.asset import Asset
from app.models.ioc import Ioc, IocSighting
from app.models.schedule import ScheduleStop
from app.models.user import User
from app.schemas.asset import AssetPatch, AssetStatusUpdate
from app.schemas.bulk import BulkItem, BulkPatch, BulkPeriodic, BulkResult, BulkStatus
from app.services import asset_service, evidence_service, schedule_service
from app.services.exceptions import ConflictError
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


async def _load(
    db: AsyncSession, ids: list[uuid.UUID], scope: ClientScope = FULL
) -> tuple[list[Asset], list[uuid.UUID]]:
    """Activos en el orden pedido (sin repetir) y los ids que no existen (o que el usuario no ve:
    para él no existen)."""
    wanted = list(dict.fromkeys(ids))
    result = await db.execute(
        scope.where(select(Asset).options(joinedload(Asset.client)).where(Asset.id.in_(wanted)))
    )
    found = {a.id: a for a in result.scalars().all()}
    return [found[i] for i in wanted if i in found], [i for i in wanted if i not in found]


async def change_status(
    db: AsyncSession,
    data: BulkStatus,
    allow_direct: bool,
    actor: User | None = None,
    scope: ClientScope = FULL,
) -> BulkResult:
    assets, missing = await _load(db, data.ids, scope)
    result = BulkResult(applied=0, missing=missing)
    update = AssetStatusUpdate(status=data.status, note=data.note)
    for asset_id in [a.id for a in assets]:
        # Se vuelve a leer cada uno: un fallo anterior hace rollback y expira la sesión.
        asset = await asset_service.get_asset(db, asset_id)
        if asset is None:
            result.missing.append(asset_id)
            continue
        value = asset.value
        if asset.status == data.status:
            result.skipped.append(BulkItem(id=asset_id, value=value, detail="Ya estaba en ese estado"))
            continue
        try:
            await asset_service.change_status(
                db, asset, update, allow_direct=allow_direct, actor=actor
            )
        except (ConflictError, ValueError) as e:
            await db.rollback()
            result.failed.append(BulkItem(id=asset_id, value=value, detail=str(e)))
            continue
        except Exception:  # Un activo que falla no corta el lote.
            logger.exception("Cambio de estado en masa: falló el activo %s", asset_id)
            await db.rollback()
            # El cambio se guarda antes de lanzar los disparadores: si lo que falló fue lanzarlos,
            # el estado ya está aplicado.
            current = await asset_service.get_asset(db, asset_id)
            if current is not None and current.status == data.status:
                result.applied += 1
                detail = "Estado cambiado, pero no se pudieron lanzar sus herramientas"
            else:
                detail = "Error inesperado; el estado no ha cambiado"
            result.failed.append(BulkItem(id=asset_id, value=value, detail=detail))
            continue
        result.applied += 1
    return result


async def set_periodic(
    db: AsyncSession, data: BulkPeriodic, scope: ClientScope = FULL
) -> BulkResult:
    """Apaga (`enabled = false`) o reanuda las periódicas de los activos. Al apagarlas se cancelan
    además sus ejecuciones periódicas que aún no han empezado (las que ya están en curso terminan)."""
    assets, missing = await _load(db, data.ids, scope)
    result = BulkResult(applied=0, missing=missing)
    for asset in assets:
        if data.enabled:
            done = await schedule_service.resume(db, [asset.id])
            detail = "No tenía periódicas apagadas"
        else:
            done = await schedule_service.stop(db, [asset.id], ScheduleStop.MANUAL)
            detail = "No tenía periódicas en marcha"
        if done:
            result.applied += 1
        else:
            result.skipped.append(BulkItem(id=asset.id, value=asset.value, detail=detail))
    if not data.enabled and assets:
        result.cancelled_runs = await schedule_service.cancel_pending_runs(db, [a.id for a in assets])
    await db.commit()
    return result


async def patch(
    db: AsyncSession, data: BulkPatch, actor: User | None = None, scope: ClientScope = FULL
) -> BulkResult:
    """Cliente, naturaleza y «no consume crédito» (con su historial, como el PATCH de un activo) y
    nota añadida."""
    assets, missing = await _load(db, data.ids, scope)
    result = BulkResult(applied=0, missing=missing)
    fields = data.model_fields_set & {"client_id", "nature", "credit_exempt"}
    note = (data.note or "").strip() if "note" in data.model_fields_set else None
    stamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%MZ")
    for asset_id in [a.id for a in assets]:
        # Se vuelve a leer cada uno: un conflicto anterior hace rollback y expira la sesión.
        asset = await asset_service.get_asset(db, asset_id)
        if asset is None:
            result.missing.append(asset_id)
            continue
        changes = {f: getattr(data, f) for f in fields if getattr(asset, f) != getattr(data, f)}
        if note:
            entry = f"[{stamp}] {note}"
            changes["notes"] = f"{asset.notes}\n\n{entry}" if asset.notes else entry
        value = asset.value
        if not changes:
            result.skipped.append(BulkItem(id=asset_id, value=value, detail="Sin cambios"))
            continue
        try:
            await asset_service.patch_asset(
                db, asset, AssetPatch(**changes), actor=actor, scope=scope
            )
        except (ConflictError, ValueError) as e:
            result.failed.append(BulkItem(id=asset_id, value=value, detail=str(e)))
            continue
        result.applied += 1
    return result


async def add_evidence(
    db: AsyncSession,
    ids: list[uuid.UUID],
    file: UploadFile,
    title: str,
    note: str | None,
    actor: User | None = None,
    scope: ClientScope = FULL,
) -> BulkResult:
    """El mismo fichero como evidencia de cada activo (una copia por activo, con su hash)."""
    assets, missing = await _load(db, ids, scope)
    result = BulkResult(applied=0, missing=missing)
    for asset in assets:
        await file.seek(0)
        await evidence_service.create_evidence(db, asset.id, file, title, note, actor=actor)
        result.applied += 1
    return result


async def delete_assets(db: AsyncSession, ids: list[uuid.UUID]) -> BulkResult:
    """Borra los activos con todo lo suyo (historial, ejecuciones, capturas, evidencias,
    avistamientos de IOCs: en cascada en la BD) y los IOCs que se queden sin avistamientos. Los
    ficheros de evidencias se borran aquí; las capturas, en el worker (el backend las monta en solo
    lectura)."""
    assets, missing = await _load(db, ids)
    found = [a.id for a in assets]
    if not found:
        return BulkResult(applied=0, missing=missing)
    ioc_ids = list(
        (
            await db.execute(
                select(IocSighting.ioc_id).where(IocSighting.asset_id.in_(found)).distinct()
            )
        ).scalars()
    )
    await db.execute(delete(Asset).where(Asset.id.in_(found)))
    if ioc_ids:
        orphan = select(func.count()).where(IocSighting.ioc_id == Ioc.id).scalar_subquery()
        await db.execute(delete(Ioc).where(Ioc.id.in_(ioc_ids), orphan == 0))
    await db.commit()

    root = evidence_service.evidence_root()
    for asset_id in found:
        shutil.rmtree(root / str(asset_id), ignore_errors=True)
    try:
        celery_app.send_task("assets.purge_captures", args=[[str(i) for i in found]])
    except Exception:  # Redis caído: el borrado ya está hecho; quedan capturas huérfanas en disco.
        logger.exception("No se pudo encolar el borrado de capturas de %d activos", len(found))
    return BulkResult(applied=len(found), missing=missing)
