"""Dependencias de autenticación y permisos de los endpoints.

- `current_user`: sesión válida (cookie) y contraseña ya cambiada. Se aplica a todos los routers
  salvo `/health` y `/auth` (`api/v1/router.py`).
- `require(Perm.X)`: además, el permiso. Devuelve el usuario (para guardar la autoría).
- `client_scope`: qué clientes ve (core/scope.py). `ensure_visible` (en todos los routers con
  sesión) responde 404 si la ruta nombra un cliente, activo, evidencia, captura o IOC que el
  usuario no ve."""

import uuid
from collections.abc import Awaitable, Callable

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.permissions import Perm, has_perm, sees_all_clients
from app.core.scope import FULL, ClientScope
from app.models.asset import Asset
from app.models.evidence import Evidence
from app.models.ioc import IocSighting
from app.models.user import User, UserClient
from app.models.web_capture import WebCapture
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


async def client_scope(
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> ClientScope:
    if sees_all_clients(user):
        return FULL
    ids = await db.scalars(select(UserClient.client_id).where(UserClient.user_id == user.id))
    return ClientScope(all=False, client_ids=frozenset(ids), unassigned=user.see_unassigned)


def _uuid(value: object) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value))
    except ValueError:
        return None


async def _visible(db: AsyncSession, scope: ClientScope, name: str, value: uuid.UUID) -> bool:
    if name == "client_id":
        return scope.allows(value)
    if name == "ioc_id":
        stmt = select(
            exists().where(
                IocSighting.ioc_id == value,
                IocSighting.asset_id == Asset.id,
                scope.asset_clause(),
            )
        )
        return bool(await db.scalar(stmt))
    if name == "asset_id":
        stmt = select(Asset.client_id).where(Asset.id == value)
    elif name == "evidence_id":
        stmt = select(Asset.client_id).join(Evidence, Evidence.asset_id == Asset.id)
        stmt = stmt.where(Evidence.id == value)
    else:  # capture_id
        stmt = select(Asset.client_id).join(WebCapture, WebCapture.asset_id == Asset.id)
        stmt = stmt.where(WebCapture.id == value)
    row = (await db.execute(stmt)).first()
    # Si no existe, que responda el endpoint (con su propio 404).
    return row is None or scope.allows(row[0])


_SCOPED_PARAMS = ("client_id", "asset_id", "evidence_id", "capture_id", "ioc_id")


async def ensure_visible(
    request: Request,
    scope: ClientScope = Depends(client_scope),
    db: AsyncSession = Depends(get_db),
) -> None:
    """404 si algún parámetro de la ruta apunta a algo fuera de la visibilidad del usuario."""
    if scope.all:
        return
    for name in _SCOPED_PARAMS:
        value = _uuid(request.path_params.get(name)) if name in request.path_params else None
        if value is not None and not await _visible(db, scope, name, value):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
