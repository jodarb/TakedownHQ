# Importar aquí todos los modelos para que Alembic los detecte (autogenerate).
from app.models.base import Base, TimestampMixin

__all__ = ["Base", "TimestampMixin"]
