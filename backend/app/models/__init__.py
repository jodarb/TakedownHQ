# Importar aquí todos los modelos para que Alembic los detecte (autogenerate).
from app.models.app_settings import AppSettings
from app.models.asset import Asset, AssetStatus, AssetType
from app.models.asset_property_change import AssetPropertyChange
from app.models.asset_status_change import AssetStatusChange
from app.models.audit import AccessLogEntry, AuditEvent
from app.models.base import Base, TimestampMixin
from app.models.client import Client
from app.models.client_credit import ClientCredit, CreditMode, CreditPeriod
from app.models.evidence import Evidence
from app.models.ioc import Ioc, IocSighting
from app.models.legit_domain import LegitDomain
from app.models.lifecycle_rule import LifecycleRule, RuleAction, RuleMatch
from app.models.provider import Provider, ProviderKind
from app.models.schedule import AssetToolSchedule, ScheduleSource, ScheduleStop
from app.models.takedown_case import (
    TakedownCase,
    TakedownCaseEvent,
)
from app.models.tool import ToolConfig, ToolRun, ToolRunStatus, ToolTrigger, ToolWordlist
from app.models.user import User, UserClient, UserRole, UserSession
from app.models.vps import VpsConnection
from app.models.watched_variant import VariantScan, VariantScanStatus, WatchedVariant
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
    "ClientCredit",
    "CreditMode",
    "CreditPeriod",
    "Evidence",
    "Ioc",
    "IocSighting",
    "LegitDomain",
    "LifecycleRule",
    "Provider",
    "ProviderKind",
    "RuleAction",
    "RuleMatch",
    "ScheduleSource",
    "ScheduleStop",
    "TakedownCase",
    "TakedownCaseEvent",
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
    "VariantScan",
    "VariantScanStatus",
    "VpsConnection",
    "WatchedVariant",
    "WebCapture",
]
