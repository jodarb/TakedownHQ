from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

EventSource = Literal["MFT", "EVTX", "Prefetch", "Registry"]


class TimelineEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    timestamp: datetime
    source: EventSource
    action: str
    artifact: str
    size: int | None
    sha256: str | None


class TimelineEventPage(BaseModel):
    total: int
    items: list[TimelineEventRead]
