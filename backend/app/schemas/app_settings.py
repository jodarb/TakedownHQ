from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.app_settings import (
    ASSET_LIST_COLUMNS,
    ASSET_LIST_REQUIRED,
    DEFAULT_ASSET_LIST_COLUMNS,
)
from app.models.ioc import Tlp
from app.tools import user_agents as ua

# Límites de cada valor (los mismos en la UI, `features/settings/GeneralSection.tsx`).
INACTIVITY_DAYS = (1, 365)
RECENT_DAYS = (1, 3650)
EVIDENCE_MB = (1, 500)
ACCESS_LOG_DAYS = (1, 365)


class UserAgentEntry(BaseModel):
    """User agent de la rotación de «Webs y capturas»."""

    label: str = Field(min_length=1, max_length=ua.LABEL_MAX)
    user_agent: str = Field(min_length=ua.UA_MIN, max_length=ua.UA_MAX)
    # Se visita como un móvil (pantalla estrecha y táctil), no solo con su cabecera.
    mobile: bool = False

    @field_validator("label", "user_agent", mode="before")
    @classmethod
    def strip(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("label")
    @classmethod
    def label_text(cls, value: str) -> str:
        if not ua.LABEL_RE.match(value):
            raise ValueError("La etiqueta no puede llevar saltos de línea ni caracteres de control")
        return value

    @field_validator("user_agent")
    @classmethod
    def printable(cls, value: str) -> str:
        if not ua.UA_RE.match(value):
            raise ValueError(
                "El user agent solo admite caracteres ASCII imprimibles (sin tildes ni saltos de "
                "línea)"
            )
        return value


class AppSettingsUpdate(BaseModel):
    schedule_inactivity_days: int = Field(ge=INACTIVITY_DAYS[0], le=INACTIVITY_DAYS[1])
    recent_registration_days: int = Field(ge=RECENT_DAYS[0], le=RECENT_DAYS[1])
    evidence_max_mb: int = Field(ge=EVIDENCE_MB[0], le=EVIDENCE_MB[1])
    ioc_default_tlp: Tlp
    access_log_days: int = Field(ge=ACCESS_LOG_DAYS[0], le=ACCESS_LOG_DAYS[1])
    allow_direct_egress: bool = True
    # Columnas de la lista de activos, en orden. Sin el campo, todas las que hay.
    asset_list_columns: list[str] = Field(default_factory=lambda: list(DEFAULT_ASSET_LIST_COLUMNS))
    # User agents añadidos a los de por defecto. Sin el campo, no cambian.
    extra_user_agents: list[UserAgentEntry] = Field(default_factory=list, max_length=ua.MAX_EXTRA)

    @field_validator("extra_user_agents")
    @classmethod
    def check_user_agents(cls, value: list[UserAgentEntry]) -> list[UserAgentEntry]:
        labels = {d["label"].lower() for d in ua.DEFAULT_USER_AGENTS}
        strings = {d["user_agent"] for d in ua.DEFAULT_USER_AGENTS}
        for entry in value:
            if entry.label.lower() in labels:
                raise ValueError(f"Ya hay un user agent con la etiqueta «{entry.label}»")
            if entry.user_agent in strings:
                raise ValueError(f"El user agent de «{entry.label}» ya está en la lista")
            labels.add(entry.label.lower())
            strings.add(entry.user_agent)
        return value

    @field_validator("asset_list_columns")
    @classmethod
    def check_columns(cls, value: list[str]) -> list[str]:
        unknown = [c for c in value if c not in ASSET_LIST_COLUMNS]
        if unknown:
            raise ValueError(f"Columnas desconocidas: {', '.join(unknown)}")
        if len(set(value)) != len(value):
            raise ValueError("Una columna está repetida")
        if ASSET_LIST_REQUIRED not in value:
            raise ValueError("La columna «Valor» no se puede quitar")
        return value


class AppSettingsRead(AppSettingsUpdate):
    model_config = ConfigDict(from_attributes=True)

    @field_validator("asset_list_columns", mode="before")
    @classmethod
    def known_columns(cls, value: list[str] | None) -> list[str]:
        """Al leer, sin las columnas que ya no existan (y con «Valor» siempre)."""
        columns = [c for c in (value or []) if c in ASSET_LIST_COLUMNS]
        columns = list(dict.fromkeys(columns))
        if ASSET_LIST_REQUIRED not in columns:
            columns.insert(0, ASSET_LIST_REQUIRED)
        return columns

    updated_at: datetime | None = None
    # Clientes con créditos: solo se lee aquí; se cambia en PUT /credits (Configuración → Créditos).
    client_credits_enabled: bool = False
    # Los de por defecto (no se editan): la UI los muestra delante de los añadidos.
    default_user_agents: list[UserAgentEntry] = Field(
        default_factory=lambda: [UserAgentEntry(**d) for d in ua.DEFAULT_USER_AGENTS]
    )

    @field_validator("extra_user_agents", mode="before")
    @classmethod
    def known_user_agents(cls, value: list | None) -> list:
        return value or []
