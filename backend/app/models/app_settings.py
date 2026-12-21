from sqlalchemy import Boolean, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin

# Única fila de la tabla: la configuración general es una sola.
APP_SETTINGS_ID = 1


class AppSettings(TimestampMixin, Base):
    """Configuración general de la aplicación (no de una herramienta concreta), editable en
    Configuración → General. Una sola fila (`id` = APP_SETTINGS_ID); si no existe, se crea con los
    valores por defecto (`settings_service.get`)."""

    __tablename__ = "app_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=APP_SETTINGS_ID)
    # Medida de seguridad: sin cambio de estado en estos días, las periódicas del activo se apagan.
    schedule_inactivity_days: Mapped[int] = mapped_column(Integer, default=30, server_default="30")
    # Vías de takedown: aviso «registro reciente» si el dominio tiene estos días o menos.
    recent_registration_days: Mapped[int] = mapped_column(
        Integer, default=90, server_default="90"
    )
    # Tamaño máximo de cada evidencia subida, en MB.
    evidence_max_mb: Mapped[int] = mapped_column(Integer, default=50, server_default="50")
    # TLP de los IOCs nuevos (marcados a mano o aceptados de las propuestas).
    ioc_default_tlp: Mapped[str] = mapped_column(String(8), default="amber", server_default="amber")
    # Días que se guarda el registro de acceso (Auditoría → Acceso); lo más antiguo se borra.
    access_log_days: Mapped[int] = mapped_column(Integer, default=30, server_default="30")
    # Salida por la IP del servidor en las herramientas que tocan al objetivo (`Tool.supports_vps`)
    # sin VPS. Desactivada, ninguna se lanza así (ni a mano ni sola): solo por el VPS.
    allow_direct_egress: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true"
    )
