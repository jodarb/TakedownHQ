"""Clientes con créditos (Configuración → Créditos). Ver models/client_credit.py."""

import uuid
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.client_credit import CreditMode, CreditPeriod

# Créditos de una bolsa o de un periodo (los mismos límites en la UI, CreditsSection.tsx).
AMOUNT = (0, 1_000_000)
# Margen para relojes desajustados al comprobar que «Contar desde» no está en el futuro.
_CLOCK_SKEW = timedelta(minutes=5)


class CreditPlan(BaseModel):
    """Bolsa fija (`amount` créditos) o renovación periódica (`amount` cada `period`)."""

    mode: CreditMode
    amount: int = Field(ge=AMOUNT[0], le=AMOUNT[1])
    period: CreditPeriod | None = None
    # Solo periódica: lo no gastado (o lo gastado de más) pasa al periodo siguiente.
    carry_over: bool = False

    @model_validator(mode="after")
    def coherent(self) -> "CreditPlan":
        if self.mode == CreditMode.PERIODIC and self.period is None:
            raise ValueError("Indica cada cuánto se renuevan los créditos")
        if self.mode == CreditMode.FIXED:
            self.period = None
            self.carry_over = False
        return self


class CreditDefaults(CreditPlan):
    """Configuración general: la que se aplica a todos y, si se marca, a los clientes nuevos."""

    apply_to_new: bool = False


class ClientCreditUpdate(CreditPlan):
    """Créditos de un cliente. Sin `starts_at`: se conserva el de antes si el plan no cambia de
    tipo, periodo o acumulación; si cambia (o es nuevo), cuenta desde ahora."""

    starts_at: datetime | None = None

    @model_validator(mode="after")
    def past_start(self) -> "ClientCreditUpdate":
        if self.starts_at is not None:
            if self.starts_at.tzinfo is None:
                raise ValueError("«Contar desde» debe incluir zona horaria (ISO 8601, p. ej. …Z)")
            if self.starts_at > datetime.now(UTC) + _CLOCK_SKEW:
                raise ValueError("«Contar desde» no puede estar en el futuro")
        return self


class CreditSettingsUpdate(BaseModel):
    enabled: bool
    defaults: CreditDefaults | None = None


class CreditApply(BaseModel):
    """Aplicar la configuración general guardada: a todos los clientes (sustituye lo que tengan)
    o solo a los que aún no tienen créditos."""

    only_missing: bool = False


class ClientCreditStatus(BaseModel):
    """Créditos de un cliente y su consumo, calculado al consultarlo.

    - Bolsa: `used` = activos desde `starts_at`; `available` = `amount`.
    - Periódica: `used` = activos del periodo actual (`period_start` a `period_end`, cuando se
      renueva). Sin acumular, `available` = `amount`; acumulando, `amount` más lo que sobró (o
      menos lo que se gastó de más) de los periodos anteriores (`carried`).
    - `remaining` = `available` − `used`; negativo si se gastó de más (solo se avisa)."""

    model_config = ConfigDict(from_attributes=True)

    mode: CreditMode
    amount: int
    period: CreditPeriod | None
    carry_over: bool
    starts_at: datetime
    period_start: datetime | None = None
    period_end: datetime | None = None
    carried: int = 0
    available: int
    used: int
    remaining: int


class ClientCreditRow(BaseModel):
    """Un cliente en Configuración → Créditos; `credits` nulo = sin créditos."""

    client_id: uuid.UUID
    name: str
    asset_count: int
    credits: ClientCreditStatus | None = None


class CreditOverview(BaseModel):
    enabled: bool
    defaults: CreditDefaults | None
    clients: list[ClientCreditRow]
