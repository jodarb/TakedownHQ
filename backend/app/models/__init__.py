# Importar aquí todos los modelos para que Alembic los detecte (autogenerate).
from app.models.asset import Asset, AssetStatus, AssetType
from app.models.asset_status_change import AssetStatusChange
from app.models.base import Base, TimestampMixin
from app.models.client import Client

__all__ = [
    "Asset",
    "AssetStatus",
    "AssetStatusChange",
    "AssetType",
    "Base",
    "Client",
    "TimestampMixin",
]
