import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class UserRole(str, enum.Enum):
    """Rol del usuario. Los permisos de cada uno están en `core/permissions.py`. Se guarda como
    texto (no como enum de PostgreSQL) para poder añadir roles sin migración."""

    READER = "reader"  # Lector: solo lee (y exporta IOCs)
    ANALYST = "analyst"  # Analista: activos, herramientas, IOCs y proveedores; sin configuración
    ADMIN = "admin"  # Admin: además clientes, borrados, configuración y usuarios
    MASTER = "master"  # Master: como admin, y además gestiona a otros masters


class User(TimestampMixin, Base):
    """Usuario local. No se borran: se desactivan (`is_active`), para conservar la autoría del
    historial y del registro de auditoría."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Siempre en minúsculas (`schemas/user.normalize_username`).
    username: Mapped[str] = mapped_column(String(64), unique=True)
    display_name: Mapped[str | None] = mapped_column(String(255), default=None)
    role: Mapped[UserRole] = mapped_column(String(20))
    # Permisos adicionales al rol (`permissions.GRANTABLE`), p. ej. «ioc.delete» para un analista.
    extra_permissions: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(default=True, server_default="true")
    # Contraseña temporal (alta, reseteo o el master inicial): hay que cambiarla al entrar.
    must_change_password: Mapped[bool] = mapped_column(default=True, server_default="true")
    failed_logins: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    password_changed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    # Visibilidad (solo lectores y analistas; admins y masters ven siempre todo): todos los
    # clientes, o los de `user_clients` y, si `see_unassigned`, los activos sin cliente.
    all_clients: Mapped[bool] = mapped_column(default=True, server_default="true")
    see_unassigned: Mapped[bool] = mapped_column(default=False, server_default="false")
    client_links: Mapped[list["UserClient"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan"
    )

    @property
    def client_ids(self) -> list[uuid.UUID]:
        return [link.client_id for link in self.client_links]

    @property
    def name(self) -> str:
        """Nombre que se muestra y que se guarda como autor (`actor_name`)."""
        return self.display_name or self.username


class UserClient(Base):
    """Clientes que ve un usuario sin `all_clients`."""

    __tablename__ = "user_clients"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    client_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("clients.id", ondelete="CASCADE"), primary_key=True, index=True
    )


class UserSession(Base):
    """Sesión iniciada. La cookie lleva un token aleatorio; aquí solo se guarda su SHA-256.
    Caduca por inactividad (`settings.session_idle_hours`) o, como mucho, en `expires_at`."""

    __tablename__ = "user_sessions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ip: Mapped[str | None] = mapped_column(String(45), default=None)
    user_agent: Mapped[str | None] = mapped_column(String(255), default=None)


def actor_fields(user: User | None) -> dict[str, object]:
    """Columnas de autoría (`actor_id`, `actor_name`) de lo que hace un usuario; vacío si lo hace
    el sistema (una herramienta, el planificador)."""
    if user is None:
        return {}
    return {"actor_id": user.id, "actor_name": user.name}
