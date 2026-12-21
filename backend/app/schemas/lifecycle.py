import uuid
from datetime import datetime
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.asset import AssetStatus
from app.models.lifecycle_rule import RuleAction, RuleMatch
from app.tools.liveness import SIGNALS

# Límites (los mismos en la UI, features/lifecycle/LifecycleSection.tsx).
CONSECUTIVE = (1, 20)
DAYS = (1, 365)
MAX_CONDITIONS = 10

_SIGNALS = {s.key: s for s in SIGNALS}


class RuleCondition(BaseModel):
    """«La señal `signal` está entre `values`»."""

    signal: str
    values: list[str] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def _check(self) -> Self:
        signal = _SIGNALS.get(self.signal)
        if signal is None:
            raise ValueError(f"Señal desconocida: {self.signal}")
        values = list(dict.fromkeys(v.strip() for v in self.values if v.strip()))
        if not values:
            raise ValueError(f"«{signal.label}»: elige al menos un valor")
        if signal.values:
            allowed = {v for v, _ in signal.values}
            wrong = [v for v in values if v not in allowed]
            if wrong:
                raise ValueError(f"«{signal.label}»: valor no válido ({', '.join(wrong)})")
        else:
            # Códigos HTTP
            if not all(v.isdigit() and 100 <= int(v) <= 599 for v in values):
                raise ValueError(f"«{signal.label}»: códigos entre 100 y 599")
        self.values = values
        return self


class LifecycleRuleWrite(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    enabled: bool = True
    from_statuses: list[AssetStatus] = Field(min_length=1)
    to_status: AssetStatus
    action: RuleAction = RuleAction.SUGGEST
    match: RuleMatch = RuleMatch.ALL
    conditions: list[RuleCondition] = Field(default_factory=list, max_length=MAX_CONDITIONS)
    previous: list[RuleCondition] = Field(default_factory=list, max_length=MAX_CONDITIONS)
    consecutive: int = Field(default=1, ge=CONSECUTIVE[0], le=CONSECUTIVE[1])
    min_days_in_status: int | None = Field(default=None, ge=DAYS[0], le=DAYS[1])

    @field_validator("name")
    @classmethod
    def _strip(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Ponle un nombre a la regla")
        return value

    @model_validator(mode="after")
    def _check(self) -> Self:
        self.from_statuses = list(dict.fromkeys(self.from_statuses))
        if self.to_status in self.from_statuses:
            raise ValueError("El estado de destino no puede ser uno de los de origen")
        if not self.conditions and self.min_days_in_status is None:
            raise ValueError(
                "Añade al menos una condición o un tiempo mínimo en el estado"
            )
        if self.previous and not self.conditions:
            raise ValueError(
                "La comprobación anterior solo tiene sentido con condiciones sobre las últimas"
            )
        if not self.conditions:
            self.consecutive = 1
        return self


class RuleConditionRead(BaseModel):
    signal: str
    values: list[str]


class LifecycleRuleRead(BaseModel):
    """Sin revalidar lo guardado: si una señal desaparece del catálogo, la regla se sigue
    mostrando (y no se cumple) hasta que el administrador la corrija."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    enabled: bool
    position: int
    from_statuses: list[AssetStatus]
    to_status: AssetStatus
    action: RuleAction
    match: RuleMatch
    conditions: list[RuleConditionRead]
    previous: list[RuleConditionRead]
    consecutive: int
    min_days_in_status: int | None
    created_at: datetime
    updated_at: datetime


class RuleOrder(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=500)


class SignalValueRead(BaseModel):
    value: str
    label: str


class SignalRead(BaseModel):
    key: str
    label: str
    help: str
    # Vacío = lista libre de códigos HTTP.
    values: list[SignalValueRead]
