"""Catálogo de herramientas. Para añadir una: subclase de Tool en este paquete y registrarla aquí."""

from app.tools.base import (
    AssetSnapshot,
    DefaultConfig,
    Tool,
    ToolApiKey,
    ToolError,
    ToolResult,
    ToolSetting,
)
from app.tools.dirbuster import DirbusterTool
from app.tools.dns import DnsTool
from app.tools.download import DownloadTool
from app.tools.hosting import HostingTool
from app.tools.liveness import LivenessTool
from app.tools.platforms import PlatformTool
from app.tools.reputation import ReputationTool
from app.tools.shortener import ShortenerTool
from app.tools.subdomains import SubdomainsTool
from app.tools.wayback import WaybackTool
from app.tools.web import WebTool
from app.tools.whois import WhoisTool

TOOLS: dict[str, Tool] = {
    tool.key: tool
    for tool in [
        WhoisTool(),
        DnsTool(),
        HostingTool(),
        SubdomainsTool(),
        WebTool(),
        LivenessTool(),
        DirbusterTool(),
        DownloadTool(),
        PlatformTool(),
        ReputationTool(),
        ShortenerTool(),
        WaybackTool(),
    ]
}

__all__ = [
    "TOOLS",
    "AssetSnapshot",
    "DefaultConfig",
    "Tool",
    "ToolApiKey",
    "ToolError",
    "ToolResult",
    "ToolSetting",
]
