import ipaddress
import re
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.asset import (
    ENABLED_ASSET_TYPES,
    AssetNature,
    AssetStatus,
    AssetType,
)
from app.models.asset_status_change import AssetHistoryField
from app.schemas.client import ClientRef
from app.schemas.schedule import AssetToolScheduleRead

_DOMAIN_RE = re.compile(r"^(?=.{1,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{2,63}$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+$")
_PHONE_RE = re.compile(r"^\+?[0-9]{6,15}$")


# Caracteres invisibles que se cuelan al copiar de informes, correos o PDF.
_INVISIBLE_RE = re.compile("[\u200b-\u200d\u2060\ufeff\u00ad]")
# Esquema defanged al principio: hxxp, hXXps, h**p, h__ps, [https], fxp…
_SCHEME_RE = re.compile(
    r"^\[?(?:h(?:xx|\*\*|__|tt)p(s?)|(https?))\]?(?=\s*(?:\[|:))", re.IGNORECASE
)
_FTP_RE = re.compile(r"^\[?fxp\]?(?=\s*(?:\[|:))", re.IGNORECASE)
# Separador del esquema: [:]//, :[//], [://], (://), [:/], : // …
_SEP_RE = re.compile(
    r"^([a-z]+)\s*(?:[\[(]\s*:\s*[\])]\s*//|:\s*[\[(]\s*//\s*[\])]|[\[(]\s*:\s*//\s*[\])]"
    r"|[\[(]\s*:\s*/\s*[\])]\s*/|:\s*//)\s*",
    re.IGNORECASE,
)
# Punto: [.], (.), {.}, [ . ], [dot], (dot), {dot}, \.
_DOT_RE = re.compile(r"[\[({]\s*(?:\.|dot)\s*[\])}]|\\\.", re.IGNORECASE)
# Punto con un solo corchete (ejemplo[.com, ejemplo.]com), solo entre caracteres de nombre.
_HALF_DOT_RE = re.compile(r"(?<=[a-z0-9-])(?:\[\.|\.\])(?=[a-z0-9-])", re.IGNORECASE)
_AT_RE = re.compile(r"[\[({]\s*(?:@|at)\s*[\])}]", re.IGNORECASE)
_SLASH_RE = re.compile(r"[\[(]\s*/\s*[\])]")
_COLON_RE = re.compile(r"[\[(]\s*:\s*[\])]")


def refang(value: str) -> str:
    """Revierte el defang habitual de dominios, URLs, IPs y correos:
    hxxps[:]//ejemplo[.]com[/]ruta → https://ejemplo.com/ruta. No toca un valor sin defang."""
    value = _INVISIBLE_RE.sub("", value).strip()
    value = _SCHEME_RE.sub(
        lambda m: (m.group(2) or "http" + m.group(1)).lower(), value, count=1
    )
    value = _FTP_RE.sub("ftp", value, count=1)
    value = _SEP_RE.sub(lambda m: m.group(1) + "://", value, count=1)
    value = _DOT_RE.sub(".", value)
    value = _HALF_DOT_RE.sub(".", value)
    value = _AT_RE.sub("@", value)
    value = _SLASH_RE.sub("/", value)
    return _COLON_RE.sub(":", value)


def normalize_domain(value: str) -> str:
    value = value.lower().rstrip(".")
    try:
        # Dominios internacionalizados (IDN) se guardan en punycode: xn--…
        value = value.encode("idna").decode("ascii")
    except UnicodeError as e:
        raise ValueError("Dominio no válido") from e
    if not _DOMAIN_RE.match(value):
        raise ValueError("Dominio no válido (sin esquema ni ruta, p. ej. ejemplo.com)")
    return value


def _normalize_url(value: str) -> str:
    parts = urlsplit(value)
    if parts.scheme.lower() not in {"http", "https", "ftp"} or not parts.hostname:
        raise ValueError("URL no válida (debe incluir esquema, p. ej. https://ejemplo.com/ruta)")
    return urlunsplit(parts._replace(scheme=parts.scheme.lower(), netloc=parts.netloc.lower()))


def _normalize_ip(value: str) -> str:
    try:
        return str(ipaddress.ip_address(value))
    except ValueError as e:
        raise ValueError("Dirección IP no válida") from e


def _normalize_email(value: str) -> str:
    if not _EMAIL_RE.match(value):
        raise ValueError("Correo electrónico no válido")
    local, domain = value.rsplit("@", 1)
    return f"{local}@{normalize_domain(domain)}"


def _normalize_phone(value: str) -> str:
    compact = re.sub(r"[\s().-]", "", value)
    if not _PHONE_RE.match(compact):
        raise ValueError("Teléfono no válido (formato internacional, p. ej. +34600123456)")
    return compact


_NORMALIZERS = {
    AssetType.DOMAIN: normalize_domain,
    AssetType.URL: _normalize_url,
    AssetType.IP: _normalize_ip,
    AssetType.EMAIL: _normalize_email,
    AssetType.PHONE: _normalize_phone,
}
_REFANG_TYPES = {AssetType.DOMAIN, AssetType.URL, AssetType.IP, AssetType.EMAIL}


# Margen para relojes desajustados al validar que una fecha no está en el futuro.
_CLOCK_SKEW = timedelta(minutes=5)


def _check_past(value: datetime | None, label: str) -> None:
    if value is None:
        return
    if value.tzinfo is None:
        raise ValueError(f"{label}: la fecha debe incluir zona horaria (ISO 8601, p. ej. …Z)")
    if value > datetime.now(UTC) + _CLOCK_SKEW:
        raise ValueError(f"{label}: la fecha no puede estar en el futuro")


class AssetUpdate(BaseModel):
    """Campos de un activo comunes al alta (AssetCreate). Tras el alta solo se modifican el cliente,
    la naturaleza, las notas y la fecha de detección (AssetPatch), el estado (con historial) y lo
    que rellenan las herramientas."""

    type: AssetType
    value: str = Field(min_length=1, max_length=4096)
    platform: str | None = Field(default=None, max_length=100)
    client_id: uuid.UUID | None = None
    notes: str | None = Field(default=None, max_length=10_000)
    detected_at: datetime | None = None
    whois_created_at: datetime | None = None
    registrar: str | None = Field(default=None, max_length=255)
    nature: AssetNature | None = None

    @model_validator(mode="after")
    def normalize(self) -> "AssetUpdate":
        _check_past(self.detected_at, "Detección")
        _check_past(self.whois_created_at, "Creación WHOIS")
        if self.whois_created_at is not None and self.type != AssetType.DOMAIN:
            raise ValueError("La fecha de creación WHOIS solo aplica a activos de tipo dominio")
        self.registrar = (self.registrar or "").strip() or None
        if self.registrar is not None and self.type != AssetType.DOMAIN:
            raise ValueError("El registrador solo aplica a activos de tipo dominio")
        value = self.value.strip()
        if self.type in _REFANG_TYPES:
            value = refang(value)
        normalizer = _NORMALIZERS.get(self.type)
        if normalizer is not None:
            value = normalizer(value)
        if not value:
            raise ValueError("El valor no puede estar vacío")
        self.value = value
        self.platform = (self.platform or "").strip() or None
        self.notes = (self.notes or "").strip() or None
        return self


class AssetCreate(AssetUpdate):
    """Alta de un activo. `value` se valida y normaliza según `type`."""

    status: AssetStatus = AssetStatus.DETECTED

    @model_validator(mode="after")
    def enabled_type(self) -> "AssetCreate":
        if self.type not in ENABLED_ASSET_TYPES:
            raise ValueError("Tipo de activo no admitido: solo dominio o URL")
        return self


# Tamaño máximo del ticket del activo (una o varias referencias).
TICKET_MAX = 500


class AssetPatch(BaseModel):
    """Cambio parcial de un activo (PATCH): solo se aplican los campos enviados; `null` los vacía."""

    client_id: uuid.UUID | None = None
    nature: AssetNature | None = None
    notes: str | None = Field(default=None, max_length=10_000)
    detected_at: datetime | None = None
    requested_at: datetime | None = None
    ticket: str | None = Field(default=None, max_length=TICKET_MAX)
    taken_down_at: datetime | None = None
    # «No consume crédito» (Configuración → Créditos). No admite `null`.
    credit_exempt: bool | None = None

    @model_validator(mode="after")
    def clean(self) -> "AssetPatch":
        if "credit_exempt" in self.model_fields_set and self.credit_exempt is None:
            raise ValueError("«No consume crédito» debe ser verdadero o falso")
        if "notes" in self.model_fields_set:
            self.notes = (self.notes or "").strip() or None
        if "ticket" in self.model_fields_set:
            self.ticket = (self.ticket or "").strip() or None
        _check_past(self.detected_at, "Detección")
        _check_past(self.requested_at, "Solicitado")
        _check_past(self.taken_down_at, "Retirado")
        return self


# Tamaño máximo de la nota de un cambio de estado (ticket, contacto y una explicación breve).
STATUS_NOTE_MAX = 500


class AssetStatusUpdate(BaseModel):
    status: AssetStatus
    note: str | None = Field(default=None, max_length=STATUS_NOTE_MAX)


class AssetStatusChangeRead(BaseModel):
    """Entrada del historial: cambio de estado (`from_status`/`to_status`) o de cliente o naturaleza
    (`from_value`/`to_value`), según `field`."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    field: AssetHistoryField
    from_status: AssetStatus | None
    to_status: AssetStatus | None
    from_value: str | None
    to_value: str | None
    note: str | None
    changed_at: datetime
    # Usuario que lo hizo (nombre en ese momento); nulo si fue una herramienta o es anterior.
    actor_name: str | None = None


class HostingEntry(BaseModel):
    """Una IP del dominio (herramienta «hosting»)."""

    ip: str
    asn: int | None = None
    as_name: str | None = None
    network: str | None = None
    org: str | None = None
    country: str | None = None
    cidr: str | None = None
    abuse_email: str | None = None
    rir: str | None = None
    cdn: str | None = None
    label: str | None = None


class AssetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    # ID visible e incremental; inmutable.
    number: int
    type: AssetType
    value: str
    platform: str | None
    notes: str | None
    client: ClientRef | None
    nature: AssetNature | None
    status: AssetStatus
    status_changed_at: datetime
    detected_at: datetime | None
    requested_at: datetime | None = None
    ticket: str | None = None
    taken_down_at: datetime | None = None
    # «No consume crédito»: no gasta un crédito del cliente.
    credit_exempt: bool = False
    whois_created_at: datetime | None
    registrar: str | None
    registrar_iana_id: str | None
    registrar_abuse_email: str | None
    registrar_abuse_phone: str | None
    registry_name: str | None = None
    registry_url: str | None = None
    subdomain_count: int | None
    dns_records: dict[str, list[str]] | None
    hosting: list[HostingEntry] | None
    websites: list[str] | None
    # Herramienta «reputation»: servicios en los que ya aparece ([] = en ninguno; nulo = sin
    # comprobar). Cada entrada: source, name, verdict, since, link, label y, en VirusTotal, engines.
    reputation: list[dict[str, Any]] | None = None
    # Herramienta «¿Sigue en línea?»: online | offline | unknown, motivo y hora de la comprobación.
    liveness_state: str | None = None
    liveness_reason: str | None = None
    liveness_checked_at: datetime | None = None
    # Cambio de estado que sugiere una regla del ciclo de vida (el analista lo confirma): estado,
    # motivo, nombre de la regla y desde cuándo.
    status_suggestion: AssetStatus | None = None
    status_suggestion_reason: str | None = None
    status_suggestion_rule: str | None = None
    status_suggestion_at: datetime | None = None
    # Periódicas de herramientas en este activo (en marcha, apagadas o fijadas en el activo).
    schedules: list[AssetToolScheduleRead] = []
    created_at: datetime
    updated_at: datetime


class AssetSubdomains(BaseModel):
    count: int | None
    items: list[str]


class DomainCandidate(BaseModel):
    """Dominio de una URL (su host o uno de sus padres) y el activo de tipo dominio que lo
    registra, si existe."""

    value: str
    registrable: bool
    asset_id: uuid.UUID | None


class AssetDomainLink(BaseModel):
    """Dominios de una URL que se pueden registrar como activos: el host y su dominio registrado
    (y los intermedios que ya estén registrados), del más específico al más general. Vacío si el
    host es una IP."""

    host: str | None
    items: list[DomainCandidate]


class WebUrlAsset(BaseModel):
    """Web de un activo (la URL que se visitó: raíz de un host o ruta descubierta) que ya está
    registrada como activo de tipo URL."""

    url: str
    asset_id: uuid.UUID


class AssetPage(BaseModel):
    total: int
    items: list[AssetRead]
