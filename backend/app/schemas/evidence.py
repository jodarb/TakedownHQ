import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, computed_field

from app.core.config import settings

EVIDENCE_TITLE_MAX = 200
EVIDENCE_NOTE_MAX = 2000


class EvidenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    # Caso al que está anexada; nulo = del activo.
    case_id: uuid.UUID | None = None
    title: str
    note: str | None
    filename: str
    content_type: str
    size: int
    sha256: str
    uploaded_at: datetime
    # Herramienta que lo guardó (p. ej. «download»); nulo si lo subió el analista.
    tool_key: str | None = None
    # Usuario que la subió (nombre en ese momento).
    actor_name: str | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def download_url(self) -> str:
        return f"{settings.api_v1_prefix}/evidence/{self.id}/file"
