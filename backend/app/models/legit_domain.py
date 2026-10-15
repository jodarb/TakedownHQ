from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class LegitDomain(TimestampMixin, Base):
    """Dominio legítimo (plataforma o servicio conocido) que las herramientas no tratan como
    sospechoso: Subdominios no lo consulta y el análisis TLS no lo muestra como dominio hermano ni
    lo propone como IOC. Cubre también sus subdominios."""

    __tablename__ = "legit_domains"

    domain: Mapped[str] = mapped_column(String(253), primary_key=True)
    note: Mapped[str | None] = mapped_column(String(500), default=None)
