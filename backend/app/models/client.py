import uuid
from typing import TYPE_CHECKING

from sqlalchemy import String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.asset import Asset


class Client(TimestampMixin, Base):
    """Cliente para el que se gestionan los takedowns."""

    __tablename__ = "clients"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), unique=True)
    notes: Mapped[str | None] = mapped_column(Text, default=None)
    # Dominios oficiales de la marca (ficha del cliente): de ellos salen las variantes que vigila
    # «Dominios parecidos» (models/watched_variant.py). Normalizados, sin repetir.
    official_domains: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")

    assets: Mapped[list["Asset"]] = relationship(back_populates="client")
