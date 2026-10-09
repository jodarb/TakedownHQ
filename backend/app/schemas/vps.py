from datetime import datetime

from pydantic import BaseModel, Field

from app.services.vps_service import CONFIG_MAX_CHARS


class VpsRead(BaseModel):
    """Resumen del VPS de salida. Nunca lleva la clave privada ni la precompartida."""

    configured: bool
    name: str | None = None
    protocol: str | None = None
    endpoint: str | None = None
    addresses: list[str] = Field(default_factory=list)
    # Clave pública del servidor (no es secreta; sirve para reconocer el VPS).
    public_key: str | None = None
    preshared_key: bool = False
    updated_at: datetime | None = None


class VpsUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    # Fichero de wg-quick completo ([Interface] + [Peer]).
    config: str = Field(min_length=1, max_length=CONFIG_MAX_CHARS)


class VpsCheckRead(BaseModel):
    """Disponibilidad del VPS: si las herramientas con «Salir por el VPS» saldrían ahora por él."""

    configured: bool
    available: bool
    detail: str | None = None


class VpsTestRead(BaseModel):
    """IP pública con la que sale el tráfico por el VPS (o el motivo del fallo)."""

    ok: bool
    ip: str | None = None
    detail: str | None = None
