"""Acciones en masa sobre activos (vista general): cambio de estado, cliente, naturaleza, nota,
evidencia y eliminación. Cada una devuelve qué se aplicó, qué se omitió y qué falló, por activo."""

import uuid

from pydantic import BaseModel, Field, model_validator

from app.models.asset import AssetNature, AssetStatus
from app.schemas.asset import STATUS_NOTE_MAX

# Tope de activos por acción (la lista carga de 500 en 500; «seleccionar todos» marca los cargados).
BULK_MAX = 2000
# Nota que se añade a las notas de cada activo.
BULK_NOTE_MAX = 2000


class BulkIds(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=BULK_MAX)


class BulkStatus(BulkIds):
    status: AssetStatus
    note: str | None = Field(default=None, max_length=STATUS_NOTE_MAX)


class BulkPeriodic(BulkIds):
    """Desactiva (`enabled = false`) o reactiva las herramientas periódicas de los activos."""

    enabled: bool


class BulkPatch(BulkIds):
    """Solo se aplican los campos enviados (como en PATCH): `client_id` nulo quita el cliente,
    `nature` nula la deja sin determinar. `note` se **añade** a las notas de cada activo."""

    client_id: uuid.UUID | None = None
    nature: AssetNature | None = None
    note: str | None = Field(default=None, max_length=BULK_NOTE_MAX)
    # «No consume crédito». No admite `null`.
    credit_exempt: bool | None = None

    @model_validator(mode="after")
    def _something(self) -> "BulkPatch":
        if not self.model_fields_set & {"client_id", "nature", "note", "credit_exempt"}:
            raise ValueError("Indica qué cambiar: cliente, naturaleza, crédito o nota")
        if "credit_exempt" in self.model_fields_set and self.credit_exempt is None:
            raise ValueError("«No consume crédito» debe ser verdadero o falso")
        if "note" in self.model_fields_set and not (self.note or "").strip():
            raise ValueError("La nota está vacía")
        return self


class BulkItem(BaseModel):
    id: uuid.UUID
    value: str
    detail: str


class BulkResult(BaseModel):
    applied: int
    # Ya estaban así (p. ej. en ese estado): no se toca nada.
    skipped: list[BulkItem] = []
    # No se pudo aplicar (p. ej. ya existe el mismo activo para ese cliente).
    failed: list[BulkItem] = []
    # Ids que no existen (borrados mientras tanto).
    missing: list[uuid.UUID] = []
    # Ejecuciones pendientes canceladas (al desactivar las periódicas).
    cancelled_runs: int = 0
