from fastapi import APIRouter

from app.api.v1.endpoints import (
    assets,
    clients,
    evidence,
    health,
    iocs,
    providers,
    tools,
    vps,
    web_captures,
)

api_router = APIRouter()
api_router.include_router(health.router, prefix="/health", tags=["health"])
api_router.include_router(clients.router, prefix="/clients", tags=["clients"])
api_router.include_router(assets.router, prefix="/assets", tags=["assets"])
api_router.include_router(tools.router, prefix="/tools", tags=["tools"])
api_router.include_router(vps.router, prefix="/vps", tags=["vps"])
api_router.include_router(providers.router, prefix="/providers", tags=["providers"])
api_router.include_router(web_captures.router, prefix="/web-captures", tags=["web-captures"])
api_router.include_router(evidence.router, prefix="/evidence", tags=["evidence"])
api_router.include_router(iocs.router, prefix="/iocs", tags=["iocs"])
