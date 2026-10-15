from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.asset import normalize_domain, refang


class LegitDomainCreate(BaseModel):
    domain: str = Field(max_length=253)
    note: str | None = Field(default=None, max_length=500)

    @field_validator("domain")
    @classmethod
    def _normalize(cls, value: str) -> str:
        # Se acepta defanged y con comodín (*.ejemplo.com): la entrada cubre los subdominios.
        return normalize_domain(refang(value.strip()).removeprefix("*."))

    @field_validator("note")
    @classmethod
    def _strip(cls, value: str | None) -> str | None:
        return (value or "").strip() or None


class LegitDomainRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    domain: str
    note: str | None
    created_at: datetime
