"""Clientes con créditos (Configuración → Créditos). Todo, también leer, solo con
`settings.manage` (admins y masters). Lo que ven analistas y lectores (consumidos y restantes junto
a cada cliente) va en `ClientRead.credits` de GET /clients."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require
from app.core.database import get_db
from app.core.permissions import Perm
from app.schemas.credit import (
    ClientCreditStatus,
    ClientCreditUpdate,
    CreditApply,
    CreditOverview,
    CreditSettingsUpdate,
)
from app.services import client_service, credit_service
from app.services.exceptions import ConflictError

router = APIRouter(dependencies=[Depends(require(Perm.SETTINGS_MANAGE))])


async def _check_client(client_id: uuid.UUID, db: AsyncSession) -> None:
    if await client_service.get_client(db, client_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found")


@router.get("", response_model=CreditOverview)
async def get_credits(db: AsyncSession = Depends(get_db)) -> CreditOverview:
    return await credit_service.overview(db)


@router.put("", response_model=CreditOverview)
async def put_credit_settings(
    data: CreditSettingsUpdate, db: AsyncSession = Depends(get_db)
) -> CreditOverview:
    """Activa o desactiva los créditos y guarda la configuración general."""
    await credit_service.update_settings(db, data)
    return await credit_service.overview(db)


@router.post("/apply", response_model=CreditOverview)
async def apply_credit_defaults(
    data: CreditApply, db: AsyncSession = Depends(get_db)
) -> CreditOverview:
    """Aplica la configuración general guardada a todos los clientes o solo a los que no tienen."""
    try:
        await credit_service.apply_defaults(db, only_missing=data.only_missing)
    except ConflictError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from e
    return await credit_service.overview(db)


@router.put("/clients/{client_id}", response_model=ClientCreditStatus)
async def put_client_credits(
    client_id: uuid.UUID, data: ClientCreditUpdate, db: AsyncSession = Depends(get_db)
) -> ClientCreditStatus:
    await _check_client(client_id, db)
    return await credit_service.set_client(db, client_id, data)


@router.delete("/clients/{client_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_client_credits(
    client_id: uuid.UUID, db: AsyncSession = Depends(get_db)
) -> Response:
    await _check_client(client_id, db)
    await credit_service.remove_client(db, client_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
