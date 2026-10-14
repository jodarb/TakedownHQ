"""VPS de salida: por él salen las herramientas que tocan al objetivo cuando tienen activado «Salir
por el VPS» (ToolConfig.use_vps), para no revelar la IP del servidor.

Protocolo genérico: WireGuard. Se guarda el fichero de wg-quick tal cual (cualquier VPS con
WireGuard sirve) y se traduce a las variables del proveedor «custom» de gluetun, el cliente que
levanta el lanzador (capture/launcher, `POST /vps/ensure`). Los contenedores de captura van entonces
en una red interna sin Internet y solo salen por el proxy de gluetun: si el túnel cae, la ejecución
falla y nunca sale por la IP del servidor (fail-closed).

La config es secreta (lleva la clave privada): se guarda cifrada (app/core/secrets.py) y la API solo
devuelve un resumen (endpoint, direcciones, clave pública del servidor).
"""

import asyncio
import base64
import binascii
import ipaddress
import logging
import socket
from dataclasses import dataclass
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import secrets
from app.core.config import settings
from app.models.vps import VPS_ID, VpsConnection

logger = logging.getLogger(__name__)

# El lanzador espera a que gluetun informe de un túnel sano (puede tardar al crearlo).
ENSURE_TIMEOUT = httpx.Timeout(120.0, connect=10.0)
CONFIG_MAX_CHARS = 8000


class VpsConfigError(ValueError):
    """La config de WireGuard no es válida. Se traduce a 422."""


class VpsUnavailableError(Exception):
    """No hay VPS configurado o el túnel no está sano: la ejecución no debe salir."""


@dataclass(frozen=True)
class WireGuardConfig:
    private_key: str
    addresses: list[str]
    public_key: str
    preshared_key: str | None
    endpoint_host: str
    endpoint_port: int
    mtu: int | None


def _key(value: str, label: str) -> str:
    try:
        raw = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError) as e:
        raise VpsConfigError(f"{label} no es una clave WireGuard válida") from e
    if len(raw) != 32:
        raise VpsConfigError(f"{label} no es una clave WireGuard válida")
    return value


def _endpoint(value: str) -> tuple[str, int]:
    host, sep, port = value.strip().rpartition(":")
    if not sep or not host or not port.isdigit() or not 0 < int(port) < 65536:
        raise VpsConfigError("Endpoint debe tener la forma host:puerto")
    return host.strip("[]"), int(port)


def parse_wireguard(text: str) -> WireGuardConfig:
    """Lee un fichero de wg-quick ([Interface] + un [Peer]). Se ignoran DNS y AllowedIPs: gluetun
    enruta todo por el túnel y resuelve el DNS por él."""
    if len(text) > CONFIG_MAX_CHARS:
        raise VpsConfigError("La configuración es demasiado larga")
    sections: list[tuple[str, dict[str, str]]] = []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            sections.append((line[1:-1].strip().lower(), {}))
            continue
        if "=" not in line or not sections:
            raise VpsConfigError(f"Línea no válida: {line[:60]}")
        key, value = line.split("=", 1)
        sections[-1][1][key.strip().lower()] = value.strip()

    interfaces = [s for name, s in sections if name == "interface"]
    peers = [s for name, s in sections if name == "peer"]
    if len(interfaces) != 1:
        raise VpsConfigError("Falta la sección [Interface] (o hay más de una)")
    if len(peers) != 1:
        raise VpsConfigError("Debe haber exactamente un [Peer] (el VPS)")
    iface, peer = interfaces[0], peers[0]

    for field, section, name in (
        ("privatekey", iface, "[Interface] PrivateKey"),
        ("address", iface, "[Interface] Address"),
        ("publickey", peer, "[Peer] PublicKey"),
        ("endpoint", peer, "[Peer] Endpoint"),
    ):
        if not section.get(field):
            raise VpsConfigError(f"Falta {name}")

    addresses = [a.strip() for a in iface["address"].split(",") if a.strip()]
    try:
        networks = [ipaddress.ip_interface(a) for a in addresses]
    except ValueError as e:
        raise VpsConfigError("Address debe ser una lista de direcciones CIDR") from e
    # Docker suele ir sin IPv6: con direcciones de ambas familias, solo las IPv4.
    if any(n.version == 4 for n in networks):
        addresses = [str(n) for n in networks if n.version == 4]

    mtu = iface.get("mtu")
    if mtu is not None and not (mtu.isdigit() and 1280 <= int(mtu) <= 1500):
        raise VpsConfigError("MTU debe estar entre 1280 y 1500")
    host, port = _endpoint(peer["endpoint"])
    preshared = peer.get("presharedkey")
    return WireGuardConfig(
        private_key=_key(iface["privatekey"], "PrivateKey"),
        addresses=addresses,
        public_key=_key(peer["publickey"], "PublicKey"),
        preshared_key=_key(preshared, "PresharedKey") if preshared else None,
        endpoint_host=host,
        endpoint_port=port,
        mtu=int(mtu) if mtu else None,
    )


async def get(db: AsyncSession) -> VpsConnection | None:
    return await db.get(VpsConnection, VPS_ID)


def summary(conn: VpsConnection | None) -> dict[str, Any]:
    """Lo que la API puede mostrar del VPS (nunca la clave privada ni la precompartida)."""
    if conn is None:
        return {"configured": False}
    wg = parse_wireguard(secrets.decrypt(conn.config))
    return {
        "configured": True,
        "name": conn.name,
        "protocol": conn.protocol,
        "endpoint": f"{wg.endpoint_host}:{wg.endpoint_port}",
        "addresses": wg.addresses,
        "public_key": wg.public_key,
        "preshared_key": wg.preshared_key is not None,
        "updated_at": conn.updated_at,
    }


async def save(db: AsyncSession, name: str, config: str) -> VpsConnection:
    parse_wireguard(config)  # Valida antes de guardar.
    try:
        encrypted = secrets.encrypt(config.strip() + "\n")
    except secrets.SecretsError as e:
        raise VpsConfigError(f"No se puede guardar cifrada: {e}") from e
    conn = await get(db)
    if conn is None:
        conn = VpsConnection(id=VPS_ID, protocol="wireguard")
        db.add(conn)
    conn.name = name.strip()
    conn.config = encrypted
    await db.commit()
    await db.refresh(conn)
    return conn


async def delete(db: AsyncSession) -> None:
    conn = await get(db)
    if conn is not None:
        await db.delete(conn)
        await db.commit()
    await _launcher("POST", "/vps/down", timeout=httpx.Timeout(30.0, connect=5.0), quiet=True)


async def _gluetun_env(conn: VpsConnection) -> dict[str, str]:
    """Variables del proveedor «custom» de gluetun. gluetun necesita la IP del endpoint: si la
    config trae un nombre, se resuelve aquí (es el VPS propio, no el objetivo)."""
    try:
        wg = parse_wireguard(secrets.decrypt(conn.config))
    except secrets.SecretsError as e:
        raise VpsUnavailableError(f"No se puede leer la config del VPS: {e}") from e
    try:
        endpoint_ip = str(ipaddress.ip_address(wg.endpoint_host))
    except ValueError:
        try:
            infos = await asyncio.get_running_loop().getaddrinfo(
                wg.endpoint_host, wg.endpoint_port, family=socket.AF_INET, type=socket.SOCK_DGRAM
            )
        except socket.gaierror as e:
            raise VpsUnavailableError(f"No se pudo resolver el endpoint del VPS: {e}") from e
        endpoint_ip = infos[0][4][0]
    env = {
        "VPN_SERVICE_PROVIDER": "custom",
        "VPN_TYPE": "wireguard",
        "VPN_ENDPOINT_IP": endpoint_ip,
        "VPN_ENDPOINT_PORT": str(wg.endpoint_port),
        "WIREGUARD_PRIVATE_KEY": wg.private_key,
        "WIREGUARD_PUBLIC_KEY": wg.public_key,
        "WIREGUARD_ADDRESSES": ",".join(wg.addresses),
    }
    if wg.preshared_key:
        env["WIREGUARD_PRESHARED_KEY"] = wg.preshared_key
    if wg.mtu:
        env["WIREGUARD_MTU"] = str(wg.mtu)
    return env


async def _launcher(
    method: str,
    path: str,
    *,
    json: dict[str, Any] | None = None,
    timeout: httpx.Timeout,  # noqa: ASYNC109  (es el de httpx, por fases: conexión y lectura)
    quiet: bool = False,
) -> dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            res = await client.request(method, f"{settings.capture_launcher_url}{path}", json=json)
        return res.json()
    except (httpx.HTTPError, ValueError) as e:
        if quiet:
            logger.warning("Lanzador no disponible (%s): %s", path, e)
            return {"ok": False, "error": f"El lanzador no respondió: {e}"}
        raise VpsUnavailableError(f"El lanzador no respondió: {e}") from e


async def ensure_tunnel(db: AsyncSession) -> dict[str, Any]:
    """Asegura que el túnel al VPS está levantado con la config actual y sano. Devuelve la salida
    para las herramientas (`params["egress"]`). Lanza VpsUnavailableError si no se puede."""
    conn = await get(db)
    if conn is None:
        raise VpsUnavailableError("No hay ningún VPS configurado (Herramientas → VPS de salida)")
    data = await _launcher(
        "POST", "/vps/ensure", json={"env": await _gluetun_env(conn)}, timeout=ENSURE_TIMEOUT
    )
    if not data.get("ok"):
        raise VpsUnavailableError(f"El túnel al VPS no está disponible: {data.get('error')}")
    return {
        "mode": "vps",
        "name": conn.name,
        "proxy": settings.vps_proxy_url,
        "net": settings.vps_network,
    }


async def tunnel_healthy() -> bool:
    """¿Sigue sano el túnel? Se comprueba al acabar una ejecución por el VPS: si cayó a mitad,
    sus resultados («no responde») no son fiables y la ejecución se da por fallida."""
    data = await _launcher(
        "GET", "/vps/status", timeout=httpx.Timeout(15.0, connect=5.0), quiet=True
    )
    return bool(data.get("healthy"))


async def check(db: AsyncSession) -> dict[str, Any]:
    """¿Saldría ahora una herramienta por el VPS? La misma comprobación que hace el worker antes de
    ejecutar: levanta el túnel si hace falta y comprueba que está sano. Si ya lo está, es inmediata."""
    if await get(db) is None:
        return {"configured": False, "available": False, "detail": "No hay ningún VPS configurado"}
    try:
        await ensure_tunnel(db)
    except VpsUnavailableError as e:
        return {"configured": True, "available": False, "detail": str(e)}
    return {"configured": True, "available": True, "detail": None}


async def test(db: AsyncSession) -> dict[str, Any]:
    """Levanta el túnel si hace falta y consulta la IP pública de salida a través de él."""
    try:
        egress = await ensure_tunnel(db)
    except VpsUnavailableError as e:
        return {"ok": False, "ip": None, "detail": str(e)}
    data = await _launcher(
        "POST",
        "/whoami",
        json={"proxy": egress["proxy"], "net": egress["net"]},
        timeout=httpx.Timeout(60.0, connect=5.0),
        quiet=True,
    )
    return {"ok": bool(data.get("ok")), "ip": data.get("ip"), "detail": data.get("error")}


async def encrypt_legacy(db: AsyncSession) -> None:
    """Cifra la config si quedó en claro (guardada antes del cifrado). Se llama al arrancar el
    backend; sin clave solo avisa en el log."""
    conn = await get(db)
    if conn is None or secrets.is_encrypted(conn.config):
        return
    try:
        conn.config = secrets.encrypt(conn.config)
    except secrets.SecretsError as e:
        logger.warning("La config del VPS está en claro en la BD y no se puede cifrar: %s", e)
        return
    await db.commit()
    logger.info("Config del VPS cifrada en la BD (estaba en claro)")
