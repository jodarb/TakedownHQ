"""Configuración general de la aplicación (Configuración → General en la UI)."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require
from app.core.database import get_db
from app.core.permissions import Perm
from app.schemas.app_settings import AppSettingsRead, AppSettingsUpdate
from app.services import settings_service

router = APIRouter()

CAN_MANAGE = [Depends(require(Perm.SETTINGS_MANAGE))]


@router.get("", response_model=AppSettingsRead)
async def get_settings(db: AsyncSession = Depends(get_db)) -> AppSettingsRead:
    return AppSettingsRead.model_validate(await settings_service.get(db))


@router.put("", response_model=AppSettingsRead, dependencies=CAN_MANAGE)
async def put_settings(
    data: AppSettingsUpdate, db: AsyncSession = Depends(get_db)
) -> AppSettingsRead:
    return AppSettingsRead.model_validate(await settings_service.update(db, data))
