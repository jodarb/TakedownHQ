import enum
import uuid
from typing import Any

from sqlalchemy import Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.asset import AssetStatus, asset_status_enum
from app.models.base import Base, TimestampMixin


class RuleAction(str, enum.Enum):
    SUGGEST = "suggest"  # Deja la sugerencia en el activo; el analista la confirma
    APPLY = "apply"  # Cambia el estado, con una nota en el historial


class RuleMatch(str, enum.Enum):
    ALL = "all"  # Todas las condiciones
    ANY = "any"  # Cualquiera de ellas


class LifecycleRule(TimestampMixin, Base):
    """Regla de cambio de estado del activo (Configuración → Ciclo de vida). Las crea el
    administrador; no hay ninguna fija en el código. Ver services/lifecycle_service.py.

    Se cumple si el activo está en uno de `from_statuses` y:
    - `conditions` (si hay) se cumplen, según `match`, en las últimas `consecutive` comprobaciones
      de «¿Sigue en línea?» hechas desde que entró en ese estado;
    - `previous` (si hay) se cumplen todas en la comprobación anterior a esas;
    - y, con `min_days_in_status`, lleva al menos esos días en el estado.
    Se evalúan por `position` y manda la primera que se cumple."""

    __tablename__ = "lifecycle_rules"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100))
    enabled: Mapped[bool] = mapped_column(default=True, server_default="true")
    position: Mapped[int] = mapped_column(Integer, default=0)
    # Estados (AssetStatus) desde los que aplica.
    from_statuses: Mapped[list[str]] = mapped_column(JSONB, default=list)
    to_status: Mapped[AssetStatus] = mapped_column(asset_status_enum)
    # RuleAction / RuleMatch como texto.
    action: Mapped[str] = mapped_column(String(10), default=RuleAction.SUGGEST.value)
    match: Mapped[str] = mapped_column(String(3), default=RuleMatch.ALL.value)
    # [{"signal": "http_class", "values": ["4xx"]}, …] (ver lifecycle_service.SIGNALS).
    conditions: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    previous: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    consecutive: Mapped[int] = mapped_column(Integer, default=1)
    min_days_in_status: Mapped[int | None] = mapped_column(Integer, default=None)
