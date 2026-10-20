"""Login, sesiones y cambio de contraseña del propio usuario."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import security
from app.core.config import settings
from app.models.user import User, UserSession
from app.schemas.user import check_password, normalize_username

# Cada cuánto se actualiza `last_seen_at` (no en cada petición).
_TOUCH_EVERY = timedelta(minutes=1)


class AuthError(Exception):
    """Login fallido. El mensaje no dice si el usuario existe."""

    def __init__(self, message: str = "Usuario o contraseña incorrectos") -> None:
        super().__init__(message)


class PasswordChangeError(Exception):
    pass


def _now() -> datetime:
    return datetime.now(UTC)


async def get_by_username(db: AsyncSession, username: str) -> User | None:
    try:
        username = normalize_username(username)
    except ValueError:
        return None
    return await db.scalar(select(User).where(User.username == username))


async def authenticate(db: AsyncSession, username: str, password: str) -> User:
    """Comprueba usuario y contraseña. Tras `login_max_failures` fallos seguidos, bloquea el usuario
    `login_lock_minutes` minutos. Un usuario desactivado no puede entrar."""
    user = await get_by_username(db, username)
    now = _now()
    if user is not None and user.locked_until is not None and user.locked_until > now:
        security.verify_password(None, password)
        raise AuthError(
            "Usuario bloqueado por demasiados intentos fallidos. Prueba dentro de unos minutos"
        )
    ok = security.verify_password(user.password_hash if user else None, password)
    if user is None or not ok or not user.is_active:
        if user is not None and not ok:
            user.failed_logins += 1
            if user.failed_logins >= settings.login_max_failures:
                user.locked_until = now + timedelta(minutes=settings.login_lock_minutes)
                user.failed_logins = 0
            await db.commit()
        raise AuthError()
    user.failed_logins = 0
    user.locked_until = None
    user.last_login_at = now
    if security.needs_rehash(user.password_hash):
        user.password_hash = security.hash_password(password)
    await db.commit()
    return user


async def create_session(
    db: AsyncSession, user: User, ip: str | None, user_agent: str | None
) -> str:
    """Abre una sesión y devuelve el token para la cookie (en la BD solo queda su hash). De paso
    borra las sesiones caducadas del usuario."""
    now = _now()
    await db.execute(
        delete(UserSession).where(
            UserSession.user_id == user.id,
            or_(
                UserSession.expires_at <= now,
                UserSession.last_seen_at <= now - timedelta(hours=settings.session_idle_hours),
            ),
        )
    )
    token = security.new_session_token()
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=security.token_hash(token),
            created_at=now,
            last_seen_at=now,
            expires_at=now + timedelta(days=settings.session_max_days),
            ip=ip,
            user_agent=(user_agent or "")[:255] or None,
        )
    )
    await db.commit()
    return token


async def resolve(db: AsyncSession, token: str) -> tuple[User, UserSession] | None:
    """Usuario y sesión de un token, si la sesión sigue viva y el usuario activo."""
    row = (
        await db.execute(
            select(UserSession, User)
            .join(User, User.id == UserSession.user_id)
            .where(UserSession.token_hash == security.token_hash(token))
        )
    ).first()
    if row is None:
        return None
    session, user = row
    now = _now()
    idle_limit = session.last_seen_at + timedelta(hours=settings.session_idle_hours)
    if not user.is_active or session.expires_at <= now or idle_limit <= now:
        await db.delete(session)
        await db.commit()
        return None
    if now - session.last_seen_at >= _TOUCH_EVERY:
        session.last_seen_at = now
        await db.commit()
    return user, session


async def revoke(db: AsyncSession, token: str) -> None:
    await db.execute(
        delete(UserSession).where(UserSession.token_hash == security.token_hash(token))
    )
    await db.commit()


async def revoke_all(
    db: AsyncSession, user_id: uuid.UUID, keep: uuid.UUID | None = None
) -> None:
    """Cierra las sesiones del usuario (menos `keep`, la actual). Sin commit."""
    stmt = delete(UserSession).where(UserSession.user_id == user_id)
    if keep is not None:
        stmt = stmt.where(UserSession.id != keep)
    await db.execute(stmt)


async def change_password(
    db: AsyncSession, user: User, current: str, new: str, keep_session: uuid.UUID | None
) -> None:
    """El propio usuario cambia su contraseña (también la temporal). Cierra sus otras sesiones."""
    if not security.verify_password(user.password_hash, current):
        raise PasswordChangeError("La contraseña actual no es correcta")
    try:
        check_password(new, user.username)
    except ValueError as e:
        raise PasswordChangeError(str(e)) from e
    if new == current:
        raise PasswordChangeError("La contraseña nueva tiene que ser distinta de la actual")
    user.password_hash = security.hash_password(new)
    user.must_change_password = False
    user.password_changed_at = _now()
    await revoke_all(db, user.id, keep=keep_session)
    await db.commit()
