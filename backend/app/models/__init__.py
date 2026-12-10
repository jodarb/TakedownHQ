# Importar aquí todos los modelos para que Alembic los detecte (autogenerate).
from app.models.app_settings import AppSettings
from app.models.asset import Asset, AssetStatus, AssetType
from app.models.asset_property_change import AssetPropertyChange
from app.models.asset_status_change import AssetStatusChange
from app.models.audit import AccessLogEntry, AuditEvent
from app.models.base import Base, TimestampMixin
from app.models.client import Client
from app.models.evidence import Evidence
from app.models.ioc import Ioc, IocSighting
from app.models.legit_domain import LegitDomain
from app.models.provider import Provider, ProviderKind
from app.models.schedule import AssetToolSchedule, ScheduleSource, ScheduleStop
from app.models.takedown_case import (
    TakedownCase,
    TakedownRequest,
    TakedownRequestEvent,
)
from app.models.tool import ToolConfig, ToolRun, ToolRunStatus, ToolTrigger, ToolWordlist
from app.models.user import User, UserClient, UserRole, UserSession
from app.models.vps import VpsConnection
from app.models.web_capture import WebCapture

__all__ = [
    "AccessLogEntry",
    "AppSettings",
    "Asset",
    "AssetPropertyChange",
    "AssetStatus",
    "AssetStatusChange",
    "AssetToolSchedule",
    "AssetType",
    "AuditEvent",
    "Base",
    "Client",
    "Evidence",
    "Ioc",
    "IocSighting",
    "LegitDomain",
    "Provider",
    "ProviderKind",
    "ScheduleSource",
    "ScheduleStop",
    "TakedownCase",
    "TakedownRequest",
    "TakedownRequestEvent",
    "TimestampMixin",
    "ToolConfig",
    "ToolRun",
    "ToolRunStatus",
    "ToolTrigger",
    "ToolWordlist",
    "User",
    "UserClient",
    "UserRole",
    "UserSession",
    "VpsConnection",
    "WebCapture",
]
