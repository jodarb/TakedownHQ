import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, computed_field

from app.core.config import settings

EVIDENCE_TITLE_MAX = 200
EVIDENCE_NOTE_MAX = 2000


class EvidenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    note: str | None
    filename: str
    content_type: str
    size: int
    sha256: str
    uploaded_at: datetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def download_url(self) -> str:
        return f"{settings.api_v1_prefix}/evidence/{self.id}/file"
