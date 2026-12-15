from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.services.vps_service import CONFIG_MAX_CHARS

VpsProtocol = Literal["wireguard", "ssh", "socks5"]


class VpsRead(BaseModel):
    """Resumen del VPS de salida. Nunca lleva claves privadas, la precompartida ni contraseñas."""

    configured: bool
    name: str | None = None
    protocol: VpsProtocol | None = None
    # host:puerto del VPS (WireGuard, SSH) o del proxy (SOCKS5).
    endpoint: str | None = None
    # WireGuard: direcciones del túnel, clave pública del servidor y si hay clave precompartida.
    addresses: list[str] = Field(default_factory=list)
    public_key: str | None = None
    preshared_key: bool = False
    # SSH y SOCKS5: usuario (en SOCKS5, nulo si no hay autenticación).
    username: str | None = None
    # SSH: clave pública del cliente (la de authorized_keys del VPS), su huella y las huellas de
    # las claves del servidor aceptadas.
    client_public_key: str | None = None
    client_key_fingerprint: str | None = None
    host_key_fingerprints: list[str] = Field(default_factory=list)
    # SOCKS5: si lleva usuario y contraseña.
    auth: bool = False
    updated_at: datetime | None = None


class VpsUpdate(BaseModel):
    """Alta o reemplazo del VPS. Cada método usa sus campos y valida en vps_service."""

    name: str = Field(min_length=1, max_length=100)
    protocol: VpsProtocol = "wireguard"
    # WireGuard: fichero de wg-quick completo ([Interface] + [Peer]).
    config: str | None = Field(default=None, max_length=CONFIG_MAX_CHARS)
    # SSH y SOCKS5.
    host: str | None = Field(default=None, max_length=255)
    port: int | None = Field(default=None, ge=1, le=65535)
    username: str | None = Field(default=None, max_length=255)
    # SOCKS5.
    password: str | None = Field(default=None, max_length=255)
    # SSH: clave privada del cliente (sin frase de paso) y claves públicas del servidor.
    private_key: str | None = Field(default=None, max_length=CONFIG_MAX_CHARS)
    host_key: str | None = Field(default=None, max_length=CONFIG_MAX_CHARS)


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
