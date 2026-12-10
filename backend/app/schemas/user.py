import re
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.permissions import Perm
from app.models.user import UserRole

PASSWORD_MIN = 12
PASSWORD_MAX = 128
_USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,63}$")


def normalize_username(value: str) -> str:
    """Usuario en minúsculas: letras, números, «.», «_» y «-», de 2 a 64 caracteres."""
    value = value.strip().lower()
    if not _USERNAME_RE.match(value):
        raise ValueError(
            "El usuario debe tener de 2 a 64 caracteres: letras, números, «.», «_» o «-»"
        )
    return value


def check_password(password: str, username: str | None = None) -> str:
    if len(password) < PASSWORD_MIN:
        raise ValueError(f"La contraseña debe tener al menos {PASSWORD_MIN} caracteres")
    if len(password) > PASSWORD_MAX:
        raise ValueError(f"La contraseña no puede tener más de {PASSWORD_MAX} caracteres")
    if username and password.strip().lower() == username.lower():
        raise ValueError("La contraseña no puede ser igual al usuario")
    return password


def _clean_display_name(value: str | None) -> str | None:
    return (value or "").strip() or None


class UserCreate(BaseModel):
    username: str = Field(max_length=64)
    display_name: str | None = Field(default=None, max_length=255)
    role: UserRole
    extra_permissions: list[Perm] = Field(default_factory=list)
    # Visibilidad (lectores y analistas; admins y masters ven siempre todo).
    all_clients: bool = True
    see_unassigned: bool = False
    client_ids: list[uuid.UUID] = Field(default_factory=list)
    # Contraseña temporal: el usuario la cambia al entrar.
    password: str = Field(max_length=PASSWORD_MAX)

    @field_validator("username")
    @classmethod
    def clean_username(cls, v: str) -> str:
        return normalize_username(v)

    @field_validator("display_name")
    @classmethod
    def clean_display(cls, v: str | None) -> str | None:
        return _clean_display_name(v)


class UserUpdate(BaseModel):
    """Solo los campos enviados."""

    display_name: str | None = Field(default=None, max_length=255)
    role: UserRole | None = None
    extra_permissions: list[Perm] | None = None
    is_active: bool | None = None
    all_clients: bool | None = None
    see_unassigned: bool | None = None
    client_ids: list[uuid.UUID] | None = None

    @field_validator("display_name")
    @classmethod
    def clean_display(cls, v: str | None) -> str | None:
        return _clean_display_name(v)


class PasswordReset(BaseModel):
    """Contraseña temporal que pone un admin; el usuario la cambia al entrar."""

    password: str = Field(max_length=PASSWORD_MAX)


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    username: str
    display_name: str | None
    name: str
    role: UserRole
    extra_permissions: list[str]
    is_active: bool
    all_clients: bool
    see_unassigned: bool
    client_ids: list[uuid.UUID]
    must_change_password: bool
    locked_until: datetime | None
    last_login_at: datetime | None
    created_at: datetime


class Me(UserRead):
    """Usuario de la sesión, con sus permisos efectivos (la UI oculta lo que no puede hacer)."""

    permissions: list[Perm]
    # Admins y masters, o con «todos los clientes».
    sees_all_clients: bool
    # Sigue con la contraseña por defecto del master inicial (`admin`): la UI avisa.
    default_password: bool = False
