import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.asset import AssetStatus, asset_status_enum
from app.models.base import Base

if TYPE_CHECKING:
    from app.models.asset import Asset


class AssetStatusChange(Base):
    """Historial de estados de un activo. El alta genera la primera entrada (from_status nulo)."""

    __tablename__ = "asset_status_changes"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assets.id", ondelete="CASCADE"), index=True
    )
    from_status: Mapped[AssetStatus | None] = mapped_column(asset_status_enum, default=None)
    to_status: Mapped[AssetStatus] = mapped_column(asset_status_enum)
    note: Mapped[str | None] = mapped_column(Text, default=None)
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    asset: Mapped["Asset"] = relationship(back_populates="status_changes")
