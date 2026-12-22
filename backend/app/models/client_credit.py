import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class CreditMode(str, enum.Enum):
    """Cómo se dan los créditos a un cliente."""

    FIXED = "fixed"  # Bolsa: `amount` créditos que se gastan (un admin la recarga subiéndola)
    PERIODIC = "periodic"  # `amount` créditos cada periodo natural (mes, trimestre o año)


class CreditPeriod(str, enum.Enum):
    """Periodo de renovación (natural, en UTC: empieza el día 1 del mes, trimestre o año)."""

    MONTH = "month"
    QUARTER = "quarter"
    YEAR = "year"


class ClientCredit(TimestampMixin, Base):
    """Créditos de un cliente (Configuración → Créditos). Sin fila, el cliente no tiene créditos.

    Cada activo del cliente dado de alta desde `starts_at` consume uno, salvo los marcados «no
    consume crédito» (`Asset.credit_exempt`). El consumo no se guarda: se cuenta al consultarlo
    (`credit_service.statuses`), así que cambiar un activo de cliente o marcarlo cuenta al momento.
    Sin créditos se avisa, pero nunca se impide dar de alta un activo."""

    __tablename__ = "client_credits"

    client_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("clients.id", ondelete="CASCADE"), primary_key=True
    )
    mode: Mapped[CreditMode] = mapped_column(String(10))
    # Créditos de la bolsa o de cada periodo.
    amount: Mapped[int] = mapped_column(Integer)
    # Solo con `mode = periodic`.
    period: Mapped[CreditPeriod | None] = mapped_column(String(10), default=None)
    # Solo con `mode = periodic`: lo no gastado (o lo gastado de más) pasa al periodo siguiente.
    carry_over: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # Desde cuándo cuentan los activos (y, acumulando, desde qué periodo).
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
