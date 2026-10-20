"""Dependencias de autenticación y permisos de los endpoints.

- `current_user`: sesión válida (cookie) y contraseña ya cambiada. Se aplica a todos los routers
  salvo `/health` y `/auth` (`api/v1/router.py`).
- `require(Perm.X)`: además, el permiso. Devuelve el usuario (para guardar la autoría)."""

from collections.abc import Awaitable, Callable

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.permissions import Perm, has_perm
from app.models.user import User
from app.services import auth_service


async def session_user(request: Request, db: AsyncSession = Depends(get_db)) -> User:
    """Usuario de la sesión, aunque tenga que cambiar la contraseña (solo para `/auth`)."""
    token = request.cookies.get(settings.session_cookie_name)
    found = await auth_service.resolve(db, token) if token else None
    if found is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="La sesión no está iniciada o ha caducado",
        )
    user, session = found
    request.state.user = user
    request.state.session_id = session.id
    return user


async def current_user(user: User = Depends(session_user)) -> User:
    if user.must_change_password:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tienes que cambiar la contraseña antes de seguir",
        )
    return user


def require(perm: Perm) -> Callable[..., Awaitable[User]]:
    async def dependency(user: User = Depends(current_user)) -> User:
        if not has_perm(user, perm):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Tu rol no tiene permiso para esta acción",
            )
        return user

    return dependency
