from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.ioc import Tlp

# Límites de cada valor (los mismos en la UI, `features/settings/GeneralSection.tsx`).
INACTIVITY_DAYS = (1, 365)
RECENT_DAYS = (1, 3650)
EVIDENCE_MB = (1, 500)
ACCESS_LOG_DAYS = (1, 365)


class AppSettingsUpdate(BaseModel):
    schedule_inactivity_days: int = Field(ge=INACTIVITY_DAYS[0], le=INACTIVITY_DAYS[1])
    recent_registration_days: int = Field(ge=RECENT_DAYS[0], le=RECENT_DAYS[1])
    evidence_max_mb: int = Field(ge=EVIDENCE_MB[0], le=EVIDENCE_MB[1])
    ioc_default_tlp: Tlp
    access_log_days: int = Field(ge=ACCESS_LOG_DAYS[0], le=ACCESS_LOG_DAYS[1])
    allow_direct_egress: bool = True


class AppSettingsRead(AppSettingsUpdate):
    model_config = ConfigDict(from_attributes=True)

    updated_at: datetime | None = None
