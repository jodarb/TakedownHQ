import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.credit import ClientCreditStatus


class ClientCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    notes: str | None = Field(default=None, max_length=10_000)

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("El nombre no puede estar vacío")
        return v


class ClientRef(BaseModel):
    """Referencia mínima a un cliente, embebida en otros recursos."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str


class ClientRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    notes: str | None
    # Dominios oficiales de la marca: de ellos salen los dominios parecidos que se vigilan.
    official_domains: list[str] = []
    asset_count: int = 0
    # Créditos y consumo; nulo si el cliente no tiene o la opción general está desactivada.
    credits: ClientCreditStatus | None = None
    created_at: datetime
    updated_at: datetime


class OfficialDomainsUpdate(BaseModel):
    """Dominios oficiales del cliente (reemplaza la lista). Admite defanged y `www.`."""

    domains: list[str] = Field(default_factory=list, max_length=100)
