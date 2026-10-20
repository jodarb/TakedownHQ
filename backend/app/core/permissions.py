"""Permisos por rol. Los endpoints comprueban permisos (`api/deps.require`), nunca roles: para
añadir un rol basta con darle su conjunto aquí.

Leer (activos, IOCs, evidencias, capturas, proveedores, configuración) solo requiere sesión,
dentro de los clientes que ve el usuario (core/scope.py)."""

import enum

from app.models.user import User, UserRole


class Perm(str, enum.Enum):
    ASSET_WRITE = "asset.write"  # Alta, edición y estado de activos, evidencias, acciones en masa
    ASSET_DELETE = "asset.delete"
    TOOL_RUN = "tool.run"  # Lanzar herramientas y gestionar periódicas
    IOC_WRITE = "ioc.write"  # Marcar, editar y desmarcar IOCs; aceptar propuestas
    IOC_DELETE = "ioc.delete"  # Borrar IOCs (también desmarcar el último avistamiento)
    CLIENT_MANAGE = "client.manage"
    PROVIDER_WRITE = "provider.write"  # Alta y edición en el catálogo
    PROVIDER_DELETE = "provider.delete"
    SETTINGS_MANAGE = "settings.manage"  # General, herramientas, VPS y dominios legítimos
    USER_MANAGE = "user.manage"
    AUDIT_READ = "audit.read"


_ANALYST = frozenset({Perm.ASSET_WRITE, Perm.TOOL_RUN, Perm.IOC_WRITE, Perm.PROVIDER_WRITE})
_ADMIN = frozenset(Perm)

ROLE_PERMS: dict[UserRole, frozenset[Perm]] = {
    UserRole.READER: frozenset(),
    UserRole.ANALYST: _ANALYST,
    UserRole.ADMIN: _ADMIN,
    UserRole.MASTER: _ADMIN,
}

# Permisos que se pueden dar uno a uno, por rol, además de los del rol.
GRANTABLE: dict[UserRole, frozenset[Perm]] = {
    UserRole.ANALYST: frozenset({Perm.IOC_DELETE}),
}


def permissions(user: User) -> frozenset[Perm]:
    role = UserRole(user.role)
    extra = {Perm(p) for p in user.extra_permissions or [] if p in Perm._value2member_map_}
    return ROLE_PERMS[role] | (extra & GRANTABLE.get(role, frozenset()))


def has_perm(user: User, perm: Perm) -> bool:
    return perm in permissions(user)


def sees_all_clients(user: User) -> bool:
    """Admins y masters ven siempre todos los clientes; el resto, según su configuración."""
    return UserRole(user.role) in (UserRole.ADMIN, UserRole.MASTER) or user.all_clients


def is_master(user: User) -> bool:
    return UserRole(user.role) == UserRole.MASTER
