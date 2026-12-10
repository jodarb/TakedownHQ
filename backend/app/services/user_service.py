"""Gestión de usuarios (admins y masters) y alta del master inicial.

Reglas:
- Solo un master crea masters, cambia el rol de un master o a master, lo desactiva o le resetea la
  contraseña. Un admin gestiona lectores, analistas y admins.
- Nadie cambia su propio rol ni se desactiva a sí mismo (no quedarse sin acceso).
- Siempre queda al menos un master activo.
- Los usuarios no se borran: se desactivan (y se cierran sus sesiones)."""

import logging
import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import security
from app.core.config import settings
from app.core.permissions import GRANTABLE, Perm, is_master
from app.models.client import Client
from app.models.user import User, UserClient, UserRole
from app.schemas.user import (
    PasswordReset,
    UserCreate,
    UserUpdate,
    check_password,
    normalize_username,
)
from app.services import auth_service
from app.services.exceptions import ConflictError

logger = logging.getLogger(__name__)


class UserForbiddenError(Exception):
    """El usuario que actúa no puede hacer eso (403)."""


class UserValidationError(Exception):
    """Datos no válidos (422)."""


async def list_users(db: AsyncSession) -> list[User]:
    result = await db.execute(select(User).order_by(User.is_active.desc(), User.username))
    return list(result.scalars().all())


async def get_user(db: AsyncSession, user_id: uuid.UUID) -> User | None:
    return await db.get(User, user_id)


def _extras(role: UserRole, perms: list[Perm]) -> list[str]:
    allowed = GRANTABLE.get(role, frozenset())
    invalid = [p.value for p in perms if p not in allowed]
    if invalid:
        raise UserValidationError(
            f"Permisos que no se pueden dar a este rol: {', '.join(sorted(invalid))}"
        )
    return sorted({p.value for p in perms})


async def _set_clients(db: AsyncSession, user: User, client_ids: list[uuid.UUID]) -> None:
    """Clientes que ve el usuario sin «todos los clientes». Todos tienen que existir."""
    wanted = set(client_ids)
    if wanted:
        found = set(await db.scalars(select(Client.id).where(Client.id.in_(wanted))))
        if found != wanted:
            raise UserValidationError("Alguno de los clientes elegidos no existe")
    user.client_links = [UserClient(client_id=c) for c in sorted(wanted)]


def _password(password: str, username: str) -> str:
    try:
        return security.hash_password(check_password(password, username))
    except ValueError as e:
        raise UserValidationError(str(e)) from e


def _guard_master_target(actor: User, target: User) -> None:
    if is_master(target) and not is_master(actor):
        raise UserForbiddenError("Solo un master puede modificar a otro master")


async def _ensure_other_master(db: AsyncSession, target: User) -> None:
    others = await db.scalar(
        select(func.count())
        .select_from(User)
        .where(User.role == UserRole.MASTER.value, User.is_active, User.id != target.id)
    )
    if not others:
        raise UserValidationError("Tiene que quedar al menos un master activo")


async def create_user(db: AsyncSession, actor: User, data: UserCreate) -> User:
    if data.role == UserRole.MASTER and not is_master(actor):
        raise UserForbiddenError("Solo un master puede crear masters")
    user = User(
        username=data.username,
        display_name=data.display_name,
        role=data.role.value,
        extra_permissions=_extras(data.role, data.extra_permissions),
        password_hash=_password(data.password, data.username),
        must_change_password=True,
        all_clients=data.all_clients,
        see_unassigned=data.see_unassigned,
        created_by_id=actor.id,
    )
    await _set_clients(db, user, data.client_ids)
    db.add(user)
    try:
        await db.commit()
    except IntegrityError as e:
        await db.rollback()
        raise ConflictError(f"Ya existe el usuario {data.username}") from e
    await db.refresh(user)
    return user


async def update_user(db: AsyncSession, actor: User, target: User, data: UserUpdate) -> User:
    fields = data.model_fields_set
    _guard_master_target(actor, target)
    role = UserRole(target.role)
    new_role = data.role if "role" in fields and data.role is not None else role
    deactivating = "is_active" in fields and data.is_active is False and target.is_active
    if target.id == actor.id and (new_role != role or deactivating):
        raise UserForbiddenError("No puedes cambiar tu propio rol ni desactivarte")
    if new_role == UserRole.MASTER and role != UserRole.MASTER and not is_master(actor):
        raise UserForbiddenError("Solo un master puede dar el rol master")
    if role == UserRole.MASTER and target.is_active and (new_role != role or deactivating):
        await _ensure_other_master(db, target)

    if "display_name" in fields:
        target.display_name = data.display_name
    if "extra_permissions" in fields and data.extra_permissions is not None:
        target.extra_permissions = _extras(new_role, data.extra_permissions)
    elif new_role != role:
        # Los permisos adicionales del rol anterior no valen para el nuevo.
        allowed = {p.value for p in GRANTABLE.get(new_role, frozenset())}
        target.extra_permissions = [p for p in target.extra_permissions if p in allowed]
    target.role = new_role.value
    if "all_clients" in fields and data.all_clients is not None:
        target.all_clients = data.all_clients
    if "see_unassigned" in fields and data.see_unassigned is not None:
        target.see_unassigned = data.see_unassigned
    if "client_ids" in fields and data.client_ids is not None:
        await _set_clients(db, target, data.client_ids)
    if "is_active" in fields and data.is_active is not None:
        target.is_active = data.is_active
        if deactivating:
            await auth_service.revoke_all(db, target.id)
    await db.commit()
    await db.refresh(target)
    return target


async def reset_password(
    db: AsyncSession, actor: User, target: User, data: PasswordReset
) -> User:
    """Contraseña temporal: hay que cambiarla al entrar. Desbloquea y cierra sus sesiones."""
    _guard_master_target(actor, target)
    target.password_hash = _password(data.password, target.username)
    target.must_change_password = True
    target.failed_logins = 0
    target.locked_until = None
    await auth_service.revoke_all(db, target.id)
    await db.commit()
    await db.refresh(target)
    return target


# Contraseña del master inicial si no se da MASTER_PASSWORD (como IntelChecker). No cumple el
# mínimo de `check_password`, así que ningún otro usuario puede tenerla.
DEFAULT_PASSWORD = "admin"


def uses_default_password(user: User) -> bool:
    """Sigue con la contraseña por defecto: la UI muestra un aviso hasta que la cambie."""
    return security.verify_password(user.password_hash, DEFAULT_PASSWORD)


async def ensure_master(db: AsyncSession) -> tuple[str, bool] | None:
    """Crea el master inicial si no hay ningún master activo. Devuelve su usuario y si se creó con
    la contraseña por defecto (`admin`, sin MASTER_PASSWORD), o None si ya había uno. Nunca cambia
    la contraseña de un usuario que ya existe.

    Con la contraseña por defecto no se obliga a cambiarla (se avisa en la UI y en el log de cada
    arranque); con MASTER_PASSWORD, sí, al entrar por primera vez."""
    exists = await db.scalar(
        select(User.id).where(User.role == UserRole.MASTER.value, User.is_active).limit(1)
    )
    if exists is not None:
        return None
    username = normalize_username(settings.master_username)
    if await auth_service.get_by_username(db, username) is not None:
        raise UserValidationError(
            f"No hay ningún master activo y el usuario «{username}» ya existe. Dale acceso con "
            f"`python -m app.cli reset-password {username} --master`"
        )
    default = not settings.master_password
    password_hash = (
        security.hash_password(DEFAULT_PASSWORD)
        if default
        else _password(settings.master_password or "", username)
    )
    db.add(
        User(
            username=username,
            display_name="Admin" if default else "Master",
            role=UserRole.MASTER.value,
            extra_permissions=[],
            password_hash=password_hash,
            must_change_password=not default,
        )
    )
    await db.commit()
    return username, default


async def default_password_users(db: AsyncSession) -> list[str]:
    """Usuarios activos que siguen con la contraseña por defecto (aviso en cada arranque)."""
    users = (await db.execute(select(User).where(User.is_active))).scalars()
    return [u.username for u in users if uses_default_password(u)]


async def cli_reset_password(
    db: AsyncSession, username: str, make_master: bool
) -> tuple[str, str]:
    """Recuperación desde la consola: contraseña temporal nueva, desbloqueado y activo (y master
    si se pide). Devuelve el usuario y la contraseña."""
    user = await auth_service.get_by_username(db, username)
    if user is None:
        raise UserValidationError(f"No existe el usuario «{username}»")
    password = security.generate_password()
    user.password_hash = security.hash_password(password)
    user.must_change_password = True
    user.failed_logins = 0
    user.locked_until = None
    user.is_active = True
    if make_master:
        user.role = UserRole.MASTER.value
        user.extra_permissions = []
    await auth_service.revoke_all(db, user.id)
    await db.commit()
    return user.username, password
