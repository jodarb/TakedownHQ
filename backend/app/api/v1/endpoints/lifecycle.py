"""Reglas del ciclo de vida (Configuración → Ciclo de vida). Ver services/lifecycle_service.py."""

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require
from app.core.database import get_db
from app.core.permissions import Perm
from app.schemas.lifecycle import (
    LifecycleRuleRead,
    LifecycleRuleWrite,
    RuleOrder,
    SignalRead,
    SignalValueRead,
)
from app.services import lifecycle_service
from app.services.exceptions import ConflictError
from app.tools.liveness import SIGNALS
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)
router = APIRouter()

CAN_MANAGE = [Depends(require(Perm.SETTINGS_MANAGE))]
NOT_FOUND = "La regla no existe"


def _refresh() -> None:
    """Recalcula las sugerencias en el worker (puede tocar muchos activos)."""
    try:
        celery_app.send_task("lifecycle.refresh")
    except Exception:
        logger.exception("No se pudo encolar el recálculo de sugerencias")


@router.get("/signals", response_model=list[SignalRead])
async def list_signals() -> list[SignalRead]:
    """Señales que pueden usar las condiciones (las de «¿Sigue en línea?»)."""
    return [
        SignalRead(
            key=s.key,
            label=s.label,
            help=s.help,
            values=[SignalValueRead(value=v, label=label) for v, label in s.values],
        )
        for s in SIGNALS
    ]


@router.get("/rules", response_model=list[LifecycleRuleRead])
async def list_lifecycle_rules(db: AsyncSession = Depends(get_db)) -> list[LifecycleRuleRead]:
    return [LifecycleRuleRead.model_validate(r) for r in await lifecycle_service.list_rules(db)]


@router.post(
    "/rules",
    response_model=LifecycleRuleRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=CAN_MANAGE,
)
async def create_lifecycle_rule(
    data: LifecycleRuleWrite, db: AsyncSession = Depends(get_db)
) -> LifecycleRuleRead:
    rule = await lifecycle_service.create_rule(db, data)
    _refresh()
    return LifecycleRuleRead.model_validate(rule)


@router.put("/rules/order", response_model=list[LifecycleRuleRead], dependencies=CAN_MANAGE)
async def reorder_lifecycle_rules(
    data: RuleOrder, db: AsyncSession = Depends(get_db)
) -> list[LifecycleRuleRead]:
    try:
        rules = await lifecycle_service.reorder(db, data.ids)
    except ConflictError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from e
    _refresh()
    return [LifecycleRuleRead.model_validate(r) for r in rules]


@router.put("/rules/{rule_id}", response_model=LifecycleRuleRead, dependencies=CAN_MANAGE)
async def update_lifecycle_rule(
    rule_id: uuid.UUID, data: LifecycleRuleWrite, db: AsyncSession = Depends(get_db)
) -> LifecycleRuleRead:
    rule = await lifecycle_service.update_rule(db, rule_id, data)
    if rule is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND)
    _refresh()
    return LifecycleRuleRead.model_validate(rule)


@router.delete("/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=CAN_MANAGE)
async def delete_lifecycle_rule(
    rule_id: uuid.UUID, db: AsyncSession = Depends(get_db)
) -> Response:
    if not await lifecycle_service.delete_rule(db, rule_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND)
    _refresh()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
