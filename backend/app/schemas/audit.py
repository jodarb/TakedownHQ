import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class AuditEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    at: datetime
    user_id: uuid.UUID | None
    username: str | None
    action: str
    category: str
    method: str
    path: str
    status_code: int
    ip: str | None
    detail: dict[str, Any] | None


class AuditPage(BaseModel):
    total: int
    items: list[AuditEventRead]


class AccessLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    at: datetime
    ip: str | None
    user_id: uuid.UUID | None
    username: str | None
    method: str
    path: str
    http_version: str
    status_code: int
    size: int | None
    duration_ms: int
    referer: str | None
    user_agent: str | None
    # La misma entrada en formato de Apache (combined + duración en ms).
    line: str


class AccessLogPage(BaseModel):
    total: int
    items: list[AccessLogRead]
