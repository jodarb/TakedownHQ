import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.asset import AssetType
from app.models.provider import ProviderKind

ChannelKind = Literal["email", "form", "phone", "web"]


def _clean_names(values: list[str]) -> list[str]:
    """Minúsculas, sin espacios ni puntos sobrantes, sin duplicados y ordenados."""
    return sorted({v.strip().lower().strip(".") for v in values if v.strip().strip(".")})


class ProviderChannel(BaseModel):
    kind: ChannelKind
    value: str = Field(min_length=1, max_length=500)
    label: str = Field(default="", max_length=200)
    preferred: bool = False

    @field_validator("value", "label")
    @classmethod
    def strip(cls, v: str) -> str:
        return v.strip()


class ProviderMatchRules(BaseModel):
    iana_ids: list[str] = Field(default_factory=list)
    asns: list[int] = Field(default_factory=list)
    ns_suffixes: list[str] = Field(default_factory=list)
    mx_suffixes: list[str] = Field(default_factory=list)
    # Dominios del proveedor para URLs, perfiles y correos (drive.google.com, instagram.com…).
    host_suffixes: list[str] = Field(default_factory=list)
    # Nombres de plataforma tal como se escriben en el activo (Instagram, WhatsApp…).
    platforms: list[str] = Field(default_factory=list)
    tlds: list[str] = Field(default_factory=list)

    @field_validator("iana_ids", "ns_suffixes", "mx_suffixes", "host_suffixes", "platforms", "tlds")
    @classmethod
    def clean(cls, v: list[str]) -> list[str]:
        return _clean_names(v)

    @field_validator("asns")
    @classmethod
    def clean_asns(cls, v: list[int]) -> list[int]:
        return sorted({a for a in v if a > 0})


class ProviderCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    kinds: list[ProviderKind] = Field(min_length=1)
    asset_types: list[AssetType] = Field(default_factory=list)
    match_rules: ProviderMatchRules = Field(default_factory=ProviderMatchRules)
    channels: list[ProviderChannel] = Field(default_factory=list, max_length=20)
    notes: str | None = Field(default=None, max_length=10_000)
    active: bool = True

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("El nombre no puede estar vacío")
        return v.strip()

    @field_validator("kinds", "asset_types")
    @classmethod
    def unique(cls, v: list) -> list:
        return list(dict.fromkeys(v))


class ProviderRead(ProviderCreate):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    updated_at: datetime
