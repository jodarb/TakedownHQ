"""Casos de takedown: cada caso es una petición de retirada a una vía, con su cronología (ver
models/takedown_case.py)."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.asset import AssetStatus, AssetType
from app.models.takedown_case import CaseStatus
from app.schemas.client import ClientRef
from app.schemas.provider import ChannelKind
from app.schemas.takedown import RouteKind

NOTE_MAX = 10_000
SUBJECT_MAX = 1_000
BODY_MAX = 100_000


def _blank_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def _required_text(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        raise ValueError("No puede estar vacío")
    return value


# --- Lectura -------------------------------------------------------------------------------


class CaseEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    from_status: CaseStatus | None
    to_status: CaseStatus | None
    note: str | None
    occurred_at: datetime
    actor_name: str | None


class TakedownCaseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    asset_id: uuid.UUID
    # Número del caso dentro del activo (1, 2, 3…).
    number: int
    # Pendiente de enviar, enviado, resuelto con éxito o resuelto sin éxito.
    status: CaseStatus
    notes: str | None
    opened_at: datetime
    closed_at: datetime | None
    actor_name: str | None
    # La vía (nulos solo en casos antiguos que no tenían solicitud).
    provider_id: uuid.UUID | None
    route_kind: str | None
    provider_name: str | None
    route_reason: str | None
    channel_kind: ChannelKind | None
    channel_value: str | None
    subject: str | None
    body: str | None
    reference: str | None
    sent_at: datetime | None
    email_evidence_id: uuid.UUID | None
    last_activity_at: datetime
    # Del más reciente al más antiguo.
    events: list[CaseEventRead]
    # Cambio de estado del activo que sugiere el caso (el analista lo confirma): «Solicitado» si
    # ya se ha enviado y el activo aún no consta como solicitado. Lo rellena el servicio.
    status_suggestion: AssetStatus | None = None


class CaseAssetRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    number: int
    type: AssetType
    value: str
    status: AssetStatus
    client: ClientRef | None


class TakedownCaseListItem(BaseModel):
    """Fila de la lista de casos (`GET /cases`)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    number: int
    status: CaseStatus
    opened_at: datetime
    closed_at: datetime | None
    asset: CaseAssetRef
    route_kind: str | None
    provider_name: str | None
    channel_value: str | None
    reference: str | None
    sent_at: datetime | None
    last_activity_at: datetime


class TakedownCaseList(BaseModel):
    items: list[TakedownCaseListItem]
    total: int


# --- Escritura -----------------------------------------------------------------------------


class TakedownCaseCreate(BaseModel):
    """Caso nuevo: la petición a una vía, pendiente de enviar o ya enviada (envío manual, fuera de la
    app). `evidence_ids` son evidencias del activo (sin caso) que pasan al caso;
    `email_evidence_id`, la del correo enviado (también pasa al caso)."""

    provider_id: uuid.UUID | None = None
    route_kind: RouteKind
    provider_name: str | None = Field(default=None, max_length=255)
    route_reason: str | None = Field(default=None, max_length=NOTE_MAX)
    channel_kind: ChannelKind
    channel_value: str = Field(min_length=1, max_length=2_000)
    subject: str | None = Field(default=None, max_length=SUBJECT_MAX)
    body: str | None = Field(default=None, max_length=BODY_MAX)
    reference: str | None = Field(default=None, max_length=255)
    notes: str | None = Field(default=None, max_length=NOTE_MAX)
    status: Literal[CaseStatus.PENDING, CaseStatus.SENT] = CaseStatus.PENDING
    # Si ya se envió: cuándo (por defecto, ahora).
    sent_at: datetime | None = None
    evidence_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)
    email_evidence_id: uuid.UUID | None = None

    _clean = field_validator(
        "provider_name", "route_reason", "subject", "body", "reference", "notes"
    )(_blank_to_none)
    _channel = field_validator("channel_value")(_required_text)


class TakedownCaseUpdate(BaseModel):
    """Edición del caso. Solo se aplican los campos enviados. Un cambio de `status` queda en sus
    eventos, con `note` si se da (sin cambio de estado, `note` es una nota); pasar a «Enviado»
    fija `sent_at` (ahora, si no se indica) y resolverlo, `closed_at`. `email_evidence_id`: una
    evidencia del caso o del activo (pasa al caso) como correo enviado."""

    status: CaseStatus | None = None
    notes: str | None = Field(default=None, max_length=NOTE_MAX)
    channel_kind: ChannelKind | None = None
    channel_value: str | None = Field(default=None, min_length=1, max_length=2_000)
    subject: str | None = Field(default=None, max_length=SUBJECT_MAX)
    body: str | None = Field(default=None, max_length=BODY_MAX)
    reference: str | None = Field(default=None, max_length=255)
    sent_at: datetime | None = None
    note: str | None = Field(default=None, max_length=NOTE_MAX)
    email_evidence_id: uuid.UUID | None = None

    _clean = field_validator("notes", "subject", "body", "reference", "note")(_blank_to_none)
    _channel = field_validator("channel_value")(_required_text)


class CaseEvidenceAttach(BaseModel):
    """Evidencias del activo (sin caso) que pasan al caso."""

    evidence_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)


class CaseEventCreate(BaseModel):
    """Respuesta del proveedor o nota del analista."""

    kind: Literal["reply", "note"]
    note: str = Field(min_length=1, max_length=NOTE_MAX)
    occurred_at: datetime | None = None

    _note = field_validator("note")(_required_text)
