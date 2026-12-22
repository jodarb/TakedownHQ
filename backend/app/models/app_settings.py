from typing import Any

from sqlalchemy import Boolean, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin

# Única fila de la tabla: la configuración general es una sola.
APP_SETTINGS_ID = 1

# Columnas que se pueden mostrar en la lista de activos (la casilla de selección va siempre).
# Mantener sincronizado con `ASSET_COLUMN_KEYS` de frontend/src/features/assets/assetColumns.ts.
ASSET_LIST_COLUMNS = (
    "number",
    "periodic",
    "type",
    "value",
    "status",
    "alert",
    "liveness",
    "platform",
    "client",
    "ticket",
    "detected_at",
    "requested_at",
    "taken_down_at",
    "whois_created_at",
    "created_at",
)
# Sin ella, una fila no dice qué activo es: no se puede quitar.
ASSET_LIST_REQUIRED = "value"
# Por defecto, todas en el orden de ASSET_LIST_COLUMNS.
DEFAULT_ASSET_LIST_COLUMNS = list(ASSET_LIST_COLUMNS)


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
    # Columnas de la lista de activos, en el orden en que se muestran (ASSET_LIST_COLUMNS).
    asset_list_columns: Mapped[list[str]] = mapped_column(
        JSONB, default=lambda: list(DEFAULT_ASSET_LIST_COLUMNS)
    )
    # User agents añadidos a los de por defecto (tools/user_agents.DEFAULT_USER_AGENTS) para la
    # rotación de «Webs y capturas»: [{label, user_agent, mobile}].
    extra_user_agents: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default="[]"
    )
    # Clientes con créditos (Configuración → Créditos). Desactivado, no se muestran ni se cuentan,
    # aunque los clientes tengan su configuración (se conserva).
    client_credits_enabled: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    # Configuración general de créditos, la que se aplica a todos los clientes y, si lo indica
    # `apply_to_new`, a los nuevos: {mode, amount, period, carry_over, apply_to_new}. Nula hasta
    # que un admin la guarda.
    credit_defaults: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
