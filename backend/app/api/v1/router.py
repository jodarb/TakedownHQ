from fastapi import APIRouter, Depends

from app.api.deps import current_user, ensure_visible
from app.api.v1.endpoints import (
    app_settings,
    asset_bulk,
    assets,
    audit,
    auth,
    cases,
    clients,
    credits,
    evidence,
    health,
    iocs,
    legit_domains,
    lifecycle,
    providers,
    tools,
    users,
    vps,
    web_captures,
)

api_router = APIRouter()
# Sin sesión: salud (healthchecks) y login.
api_router.include_router(health.router, prefix="/health", tags=["health"])
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])

# El resto, con sesión. Leer solo requiere sesión; cada endpoint que modifica algo pide además su
# permiso (`require(Perm.X)`, ver core/permissions.py). `ensure_visible`: 404 si la ruta nombra
# algo de un cliente que el usuario no ve (core/scope.py); los listados filtran aparte.
protected = APIRouter(dependencies=[Depends(current_user), Depends(ensure_visible)])
protected.include_router(clients.router, prefix="/clients", tags=["clients"])
# Antes que /assets: si no, «bulk» se tomaría por el id de un activo.
protected.include_router(asset_bulk.router, prefix="/assets/bulk", tags=["assets"])
protected.include_router(assets.router, prefix="/assets", tags=["assets"])
protected.include_router(cases.asset_router, prefix="/assets", tags=["cases"])
protected.include_router(cases.router, prefix="/cases", tags=["cases"])
protected.include_router(app_settings.router, prefix="/settings", tags=["settings"])
protected.include_router(credits.router, prefix="/credits", tags=["credits"])
protected.include_router(tools.router, prefix="/tools", tags=["tools"])
protected.include_router(lifecycle.router, prefix="/lifecycle", tags=["lifecycle"])
protected.include_router(vps.router, prefix="/vps", tags=["vps"])
protected.include_router(providers.router, prefix="/providers", tags=["providers"])
protected.include_router(web_captures.router, prefix="/web-captures", tags=["web-captures"])
protected.include_router(evidence.router, prefix="/evidence", tags=["evidence"])
protected.include_router(iocs.router, prefix="/iocs", tags=["iocs"])
protected.include_router(
    legit_domains.router, prefix="/legit-domains", tags=["legit-domains"]
)
protected.include_router(users.router, prefix="/users", tags=["users"])
protected.include_router(audit.router, prefix="/audit", tags=["audit"])
api_router.include_router(protected)
