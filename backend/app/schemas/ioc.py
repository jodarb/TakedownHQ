import enum
import re
import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.asset import AssetType
from app.models.ioc import Confidence, IocType, Tlp
from app.schemas.asset import (
    _normalize_email,
    _normalize_ip,
    _normalize_phone,
    _normalize_url,
    normalize_domain,
    refang,
)

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _normalize_sha256(value: str) -> str:
    value = value.lower()
    if not _SHA256_RE.match(value):
        raise ValueError("Hash SHA-256 no válido (64 caracteres hexadecimales)")
    return value


_NORMALIZERS = {
    IocType.DOMAIN: normalize_domain,
    IocType.URL: _normalize_url,
    IocType.IP: _normalize_ip,
    IocType.EMAIL: _normalize_email,
    IocType.PHONE: _normalize_phone,
    IocType.HASH_SHA256: _normalize_sha256,
}
_REFANG = {IocType.DOMAIN, IocType.URL, IocType.IP, IocType.EMAIL, IocType.WEBHOOK}


def normalize_ioc(type: IocType, raw: str) -> str:
    """Valor normalizado según el tipo (admite valores defanged); lanza ValueError si no es válido."""
    value = raw.strip()
    if type in _REFANG:
        value = refang(value)
    normalizer = _NORMALIZERS.get(type)
    value = normalizer(value) if normalizer else value
    if not value:
        raise ValueError("El valor no puede estar vacío")
    return value


def _clean_tags(tags: list[str]) -> list[str]:
    return sorted({t.strip().lower() for t in tags if t.strip()})[:30]


class IocCreate(BaseModel):
    """Marca un valor como IOC. Si ya existe (mismo tipo y valor normalizado), se reutiliza y se
    añade o actualiza el avistamiento en el activo indicado."""

    type: IocType
    value: str = Field(min_length=1, max_length=4096)
    # Sin TLP, el de la configuración general (`AppSettings.ioc_default_tlp`, AMBER por defecto).
    tlp: Tlp | None = None
    confidence: Confidence = Confidence.MEDIUM
    tags: list[str] = Field(default_factory=list)
    notes: str | None = Field(default=None, max_length=10_000)
    shareable: bool = True
    # Activo en el que se ha visto (opcional para IOCs sueltos) y dónde.
    asset_id: uuid.UUID | None = None
    context: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def normalize(self) -> "IocCreate":
        self.value = normalize_ioc(self.type, self.value)
        self.tags = _clean_tags(self.tags)
        self.notes = (self.notes or "").strip() or None
        return self


class IocUpdate(BaseModel):
    """Cambio parcial (solo los campos enviados). El tipo y el valor no se editan."""

    tlp: Tlp | None = None
    confidence: Confidence | None = None
    tags: list[str] | None = None
    notes: str | None = Field(default=None, max_length=10_000)
    shareable: bool | None = None

    @field_validator("tags")
    @classmethod
    def clean(cls, v: list[str] | None) -> list[str] | None:
        return None if v is None else _clean_tags(v)


class IocSightingRead(BaseModel):
    asset_id: uuid.UUID
    asset_type: AssetType
    asset_value: str
    client_name: str | None
    source: str
    context: str | None
    first_seen: datetime
    last_seen: datetime


class IocRead(BaseModel):
    id: uuid.UUID
    type: IocType
    value: str
    tlp: Tlp
    confidence: Confidence
    tags: list[str]
    notes: str | None
    shareable: bool
    first_seen: datetime
    last_seen: datetime
    created_at: datetime
    updated_at: datetime
    sightings: list[IocSightingRead] = []


class IocPage(BaseModel):
    total: int
    items: list[IocRead]


class ExportFormat(str, enum.Enum):
    CSV = "csv"
    STIX = "stix"
    MISP = "misp"


class ExportTlp(str, enum.Enum):
    """TLP máximo de una exportación. RED no se exporta nunca."""

    CLEAR = "clear"
    GREEN = "green"
    AMBER = "amber"


class IocExportSummary(BaseModel):
    matching: int
    exportable: int
    excluded_not_shareable: int
    excluded_tlp: int
    stix_unsupported: int


class IocSuggestion(BaseModel):
    """Valor que ha encontrado una herramienta en el activo y que aún no está marcado como IOC."""

    type: IocType
    value: str
    context: str
    # Herramienta y ejecución de origen (quedan en el avistamiento al aceptarlo).
    source: str
    tool_run_id: uuid.UUID | None = None


class IocKey(BaseModel):
    type: IocType
    value: str


class IocSuggestionAccept(BaseModel):
    """Propuestas que se aceptan; sin `items`, todas."""

    items: list[IocKey] | None = Field(default=None, max_length=1000)


class IocSuggestionAcceptResult(BaseModel):
    marked: int
