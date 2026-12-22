import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class WatchedVariantRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    base_domain: str
    variant: str
    fuzzer: str
    unicode: str | None
    registered: bool
    resolves: bool
    has_mx: bool
    ips: list[str]
    ns: list[str]
    mx: list[str]
    whois_created_at: datetime | None
    registrar: str | None
    first_seen_at: datetime
    registered_at: datetime | None
    last_checked_at: datetime | None
    changed_at: datetime | None
    change_summary: str | None
    # Activo de tipo dominio del mismo cliente que ya la registra.
    asset_id: uuid.UUID | None = None


class VariantScanRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: str
    summary: dict[str, Any] | None
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    actor_name: str | None


class VariantCounts(BaseModel):
    total: int = 0
    registered: int = 0
    resolves: int = 0
    has_mx: int = 0


class VariantPage(BaseModel):
    # Variantes que cumplen los filtros (las devueltas pueden ser menos: `limit`).
    total: int
    counts: VariantCounts
    items: list[WatchedVariantRead]
    scan: VariantScanRead | None
