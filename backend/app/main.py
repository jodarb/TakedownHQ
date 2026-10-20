import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.audit import audit_middleware
from app.core.config import settings
from app.core.database import SessionLocal
from app.services import vps_service

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    # Cifra la config del VPS si quedó en claro de antes del cifrado. Un fallo no impide arrancar.
    try:
        async with SessionLocal() as db:
            await vps_service.encrypt_legacy(db)
    except Exception:
        logger.exception("No se pudo revisar el cifrado de la config del VPS")
    yield


app = FastAPI(
    title=settings.project_name,
    openapi_url=f"{settings.api_v1_prefix}/openapi.json",
    lifespan=lifespan,
)

# Registro de auditoría (core/audit.py). Va antes de CORS para que este quede por fuera.
app.middleware("http")(audit_middleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.api_v1_prefix)
