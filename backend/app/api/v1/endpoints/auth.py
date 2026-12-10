"""Login, logout, usuario de la sesión y cambio de la propia contraseña. La sesión va en una
cookie HttpOnly y SameSite=Strict (`settings.session_cookie_*`)."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import session_user
from app.core.audit import client_ip
from app.core.config import settings
from app.core.database import get_db
from app.core.permissions import permissions, sees_all_clients
from app.models.user import User
from app.schemas.auth import LoginRequest, PasswordChange
from app.schemas.user import Me, UserRead
from app.services import auth_service, user_service

router = APIRouter()


def _me(user: User) -> Me:
    return Me(
        **UserRead.model_validate(user).model_dump(),
        permissions=sorted(permissions(user), key=lambda p: p.value),
        sees_all_clients=sees_all_clients(user),
        default_password=user_service.uses_default_password(user),
    )


@router.post("/login", response_model=Me)
async def login(
    data: LoginRequest, request: Request, response: Response, db: AsyncSession = Depends(get_db)
) -> Me:
    request.state.audit_username = data.username.strip().lower()[:64]
    try:
        user = await auth_service.authenticate(db, data.username, data.password)
    except auth_service.AuthError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e)) from e
    request.state.user = user
    token = await auth_service.create_session(
        db, user, client_ip(request), request.headers.get("user-agent")
    )
    response.set_cookie(
        settings.session_cookie_name,
        token,
        max_age=settings.session_max_days * 86400,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="strict",
        path=settings.api_v1_prefix,
    )
    return _me(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request, user: User = Depends(session_user), db: AsyncSession = Depends(get_db)
) -> Response:
    token = request.cookies.get(settings.session_cookie_name)
    if token:
        await auth_service.revoke(db, token)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(settings.session_cookie_name, path=settings.api_v1_prefix)
    return response


@router.get("/me", response_model=Me)
async def me(user: User = Depends(session_user)) -> Me:
    """Usuario de la sesión y sus permisos. Si `must_change_password`, el resto de la API responde
    403 hasta que la cambie."""
    return _me(user)


@router.post("/password", response_model=Me)
async def change_password(
    data: PasswordChange,
    request: Request,
    user: User = Depends(session_user),
    db: AsyncSession = Depends(get_db),
) -> Me:
    """Cambia la contraseña del propio usuario y cierra sus otras sesiones."""
    try:
        await auth_service.change_password(
            db, user, data.current_password, data.new_password, request.state.session_id
        )
    except auth_service.PasswordChangeError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e)) from e
    return _me(user)
