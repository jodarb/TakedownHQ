from fastapi import APIRouter

from app.api.v1.endpoints import clients, health, assets

api_router = APIRouter()
api_router.include_router(health.router, prefix="/health", tags=["health"])
api_router.include_router(clients.router, prefix="/clients", tags=["clients"])
api_router.include_router(assets.router, prefix="/assets", tags=["assets"])
