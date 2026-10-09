"""Catálogo de herramientas. Para añadir una: subclase de Tool en este paquete y registrarla aquí."""

from app.tools.base import (
    AssetSnapshot,
    DefaultConfig,
    Tool,
    ToolError,
    ToolResult,
    ToolSetting,
)
from app.tools.dns import DnsTool
from app.tools.hosting import HostingTool
from app.tools.liveness import LivenessTool
from app.tools.subdomains import SubdomainsTool
from app.tools.web import WebTool
from app.tools.whois import WhoisTool

# Importada después de «web» porque reutiliza su resumen de TLS (app.tools.web._tls_summary).
from app.tools.dirbuster import DirbusterTool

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
    ]
}

__all__ = [
    "TOOLS",
    "AssetSnapshot",
    "DefaultConfig",
    "Tool",
    "ToolError",
    "ToolResult",
    "ToolSetting",
]
