"""Gestión de usuarios (Configuración → Usuarios). Solo admins y masters; las reglas entre roles
están en `services/user_service.py`."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require
from app.core.database import get_db
from app.core.permissions import Perm
from app.models.user import User
from app.schemas.user import PasswordReset, UserCreate, UserRead, UserUpdate
from app.services import user_service
from app.services.exceptions import ConflictError

router = APIRouter()

MANAGE = Depends(require(Perm.USER_MANAGE))


async def _get_or_404(db: AsyncSession, user_id: uuid.UUID) -> User:
    user = await user_service.get_user(db, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


def _http(e: Exception) -> HTTPException:
    if isinstance(e, user_service.UserForbiddenError):
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    if isinstance(e, ConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))


_ERRORS = (user_service.UserForbiddenError, user_service.UserValidationError, ConflictError)


@router.get("", response_model=list[UserRead])
async def list_users(_: User = MANAGE, db: AsyncSession = Depends(get_db)) -> list[UserRead]:
    return [UserRead.model_validate(u) for u in await user_service.list_users(db)]


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def create_user(
    data: UserCreate, actor: User = MANAGE, db: AsyncSession = Depends(get_db)
) -> UserRead:
    try:
        return UserRead.model_validate(await user_service.create_user(db, actor, data))
    except _ERRORS as e:
        raise _http(e) from e


@router.patch("/{user_id}", response_model=UserRead)
async def update_user(
    user_id: uuid.UUID, data: UserUpdate, actor: User = MANAGE, db: AsyncSession = Depends(get_db)
) -> UserRead:
    """Nombre, rol, permisos adicionales y si está activo (solo los campos enviados)."""
    target = await _get_or_404(db, user_id)
    try:
        return UserRead.model_validate(await user_service.update_user(db, actor, target, data))
    except _ERRORS as e:
        raise _http(e) from e


@router.post("/{user_id}/password", response_model=UserRead)
async def reset_user_password(
    user_id: uuid.UUID,
    data: PasswordReset,
    actor: User = MANAGE,
    db: AsyncSession = Depends(get_db),
) -> UserRead:
    """Pone una contraseña temporal (hay que cambiarla al entrar), desbloquea y cierra sesiones."""
    target = await _get_or_404(db, user_id)
    try:
        return UserRead.model_validate(
            await user_service.reset_password(db, actor, target, data)
        )
    except _ERRORS as e:
        raise _http(e) from e
