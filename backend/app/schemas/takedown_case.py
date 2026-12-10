"""Casos de takedown: un caso por activo, con sus solicitudes y los eventos de cada una (ver
models/takedown_case.py)."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.asset import AssetStatus, AssetType
from app.models.takedown_case import CaseStatus, RequestStatus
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


class RequestEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    from_status: RequestStatus | None
    to_status: RequestStatus | None
    note: str | None
    occurred_at: datetime
    actor_name: str | None


class TakedownRequestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    provider_id: uuid.UUID | None
    route_kind: str
    provider_name: str | None
    route_reason: str | None
    channel_kind: ChannelKind
    channel_value: str
    subject: str | None
    body: str | None
    evidence_ids: list[uuid.UUID]
    reference: str | None
    status: RequestStatus
    sent_at: datetime | None
    last_activity_at: datetime
    created_at: datetime
    actor_name: str | None
    # Del más reciente al más antiguo.
    events: list[RequestEventRead]


class TakedownCaseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    asset_id: uuid.UUID
    status: CaseStatus
    notes: str | None
    close_reason: str | None
    opened_at: datetime
    closed_at: datetime | None
    actor_name: str | None
    requests: list[TakedownRequestRead]
    # Cambio de estado del activo que sugiere el caso (el analista lo confirma): «Solicitado» si
    # ya se ha enviado alguna solicitud y el activo aún no consta como solicitado. Lo rellena
    # el servicio.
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

    id: uuid.UUID
    status: CaseStatus
    opened_at: datetime
    closed_at: datetime | None
    asset: CaseAssetRef
    requests_total: int
    # Solicitudes por estado (solo los que tienen alguna).
    requests_by_status: dict[RequestStatus, int]
    # Proveedores a los que se ha pedido (sin repetir, en orden de alta).
    providers: list[str]
    last_activity_at: datetime | None


class TakedownCaseList(BaseModel):
    items: list[TakedownCaseListItem]
    total: int


# --- Escritura -----------------------------------------------------------------------------


class TakedownCaseCreate(BaseModel):
    notes: str | None = Field(default=None, max_length=NOTE_MAX)

    _clean = field_validator("notes")(_blank_to_none)


class TakedownCaseUpdate(BaseModel):
    """Cerrar o reabrir el caso, y sus notas. Solo se aplican los campos enviados."""

    status: CaseStatus | None = None
    notes: str | None = Field(default=None, max_length=NOTE_MAX)
    close_reason: str | None = Field(default=None, max_length=NOTE_MAX)

    _clean = field_validator("notes", "close_reason")(_blank_to_none)


class TakedownRequestCreate(BaseModel):
    """Solicitud a una vía. Se crea como borrador o ya enviada (envío manual, fuera de la app)."""

    provider_id: uuid.UUID | None = None
    route_kind: RouteKind
    provider_name: str | None = Field(default=None, max_length=255)
    route_reason: str | None = Field(default=None, max_length=NOTE_MAX)
    channel_kind: ChannelKind
    channel_value: str = Field(min_length=1, max_length=2_000)
    subject: str | None = Field(default=None, max_length=SUBJECT_MAX)
    body: str | None = Field(default=None, max_length=BODY_MAX)
    evidence_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)
    reference: str | None = Field(default=None, max_length=255)
    status: Literal[RequestStatus.DRAFT, RequestStatus.SENT] = RequestStatus.DRAFT
    # Si ya se envió: cuándo (por defecto, ahora).
    sent_at: datetime | None = None

    _clean = field_validator("provider_name", "route_reason", "subject", "body", "reference")(
        _blank_to_none
    )
    _channel = field_validator("channel_value")(_required_text)


class TakedownRequestUpdate(BaseModel):
    """Edición de una solicitud. Solo se aplican los campos enviados. Un cambio de estado queda en
    sus eventos, con `note` si se da; pasar a «Enviada» fija `sent_at` (ahora, si no se indica)."""

    channel_kind: ChannelKind | None = None
    channel_value: str | None = Field(default=None, min_length=1, max_length=2_000)
    subject: str | None = Field(default=None, max_length=SUBJECT_MAX)
    body: str | None = Field(default=None, max_length=BODY_MAX)
    evidence_ids: list[uuid.UUID] | None = Field(default=None, max_length=100)
    reference: str | None = Field(default=None, max_length=255)
    status: RequestStatus | None = None
    sent_at: datetime | None = None
    note: str | None = Field(default=None, max_length=NOTE_MAX)

    _clean = field_validator("subject", "body", "reference", "note")(_blank_to_none)
    _channel = field_validator("channel_value")(_required_text)


class RequestEventCreate(BaseModel):
    """Respuesta del proveedor o nota del analista."""

    kind: Literal["reply", "note"]
    note: str = Field(min_length=1, max_length=NOTE_MAX)
    occurred_at: datetime | None = None

    _note = field_validator("note")(_required_text)
