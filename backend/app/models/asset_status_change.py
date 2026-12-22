import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.asset import AssetStatus, asset_status_enum
from app.models.base import Base

if TYPE_CHECKING:
    from app.models.asset import Asset


class AssetHistoryField(str, enum.Enum):
    """Qué cambió en una entrada del historial del activo."""

    STATUS = "status"
    CLIENT = "client"
    NATURE = "nature"
    CREDIT = "credit"  # «No consume crédito»: from_value/to_value = CREDIT_EXEMPT o CREDIT_COUNTS


# Valores de `from_value`/`to_value` en los cambios de `field = credit`.
CREDIT_COUNTS = "counts"
CREDIT_EXEMPT = "exempt"


class AssetStatusChange(Base):
    """Historial del activo: cambios de estado, cliente, naturaleza y «no consume crédito».

    - Estado (`field = status`): `from_status` y `to_status`. El alta genera la primera entrada
      (`from_status` nulo).
    - Cliente y naturaleza: `from_value` y `to_value` (nombre del cliente en ese momento, o el
      valor de `AssetNature`); nulo = sin cliente / sin determinar.
    """

    __tablename__ = "asset_status_changes"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assets.id", ondelete="CASCADE"), index=True
    )
    field: Mapped[AssetHistoryField] = mapped_column(
        String(20), default=AssetHistoryField.STATUS, server_default=AssetHistoryField.STATUS.value
    )
    from_status: Mapped[AssetStatus | None] = mapped_column(asset_status_enum, default=None)
    to_status: Mapped[AssetStatus | None] = mapped_column(asset_status_enum, default=None)
    from_value: Mapped[str | None] = mapped_column(Text, default=None)
    to_value: Mapped[str | None] = mapped_column(Text, default=None)
    note: Mapped[str | None] = mapped_column(Text, default=None)
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # Quién lo hizo: el usuario (y su nombre en ese momento); nulos si lo hizo una herramienta o
    # es anterior a los usuarios.
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    actor_name: Mapped[str | None] = mapped_column(String(255), default=None)

    asset: Mapped["Asset"] = relationship(back_populates="status_changes")
