"""VPS de salida: por él salen las herramientas que tocan al objetivo cuando tienen activado «Salir
por el VPS» (ToolConfig.use_vps), para no revelar la IP del servidor.

Tres métodos (`VpsConnection.protocol`), todos con el mismo resultado: el lanzador
(capture/launcher, `POST /vps/ensure`) levanta el contenedor `takedownhq-vps`, que sirve un proxy
HTTP en :8888, y los contenedores de captura van en una red interna sin Internet cuya única salida
es ese proxy. Si la salida cae, la ejecución falla y nunca sale por la IP del servidor (fail-closed).

- `wireguard`: se guarda el fichero de wg-quick tal cual y se traduce a las variables del proveedor
  «custom» de gluetun.
- `ssh`: la pasarela (capture/gateway) abre `ssh -D` al VPS con una clave privada y solo acepta las
  claves del servidor indicadas. Se guarda en JSON.
- `socks5`: la pasarela reenvía a un servidor SOCKS5 (propio o de un proveedor), con usuario y
  contraseña opcionales. Se guarda en JSON. Sin cifrado entre el servidor y el proxy.

La config es secreta (claves privadas, contraseñas): se guarda cifrada (app/core/secrets.py) y la
API solo devuelve un resumen.
"""

import asyncio
import base64
import binascii
import hashlib
import ipaddress
import json
import logging
import re
import socket
from dataclasses import asdict, dataclass
from typing import Any

import httpx
from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import secrets
from app.core.config import settings
from app.models.vps import VPS_ID, VpsConnection

logger = logging.getLogger(__name__)

# El lanzador espera a que gluetun informe de un túnel sano (puede tardar al crearlo).
ENSURE_TIMEOUT = httpx.Timeout(120.0, connect=10.0)
CONFIG_MAX_CHARS = 8000
PROTOCOLS = ("wireguard", "ssh", "socks5")
DEFAULT_PORTS = {"ssh": 22, "socks5": 1080}

# El mismo criterio que el lanzador (HOST_RE de capture/launcher/app.py).
_HOST_RE = re.compile(r"^(?=.{1,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{2,63}$")
_SSH_USER_RE = re.compile(r"^[A-Za-z0-9._][A-Za-z0-9._-]{0,63}$")
# Usuario y contraseña del SOCKS5: van a la config del proxy de la pasarela, así que ASCII
# imprimible sin espacios ni los caracteres @ : # \ (y hasta 255, el máximo del protocolo).
_SOCKS_CRED_RE = re.compile(r"^[!-~]{1,255}$")
_SOCKS_FORBIDDEN = set("@:#\\")
_SSH_HOST_KEY_TYPES = {
    "ssh-ed25519",
    "ssh-rsa",
    "ecdsa-sha2-nistp256",
    "ecdsa-sha2-nistp384",
    "ecdsa-sha2-nistp521",
}
_MAX_HOST_KEYS = 10


class VpsConfigError(ValueError):
    """La config del VPS no es válida. Se traduce a 422."""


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


@dataclass(frozen=True)
class SshConfig:
    host: str
    port: int
    username: str
    # Clave privada en formato OpenSSH, sin frase de paso (se normaliza al guardar).
    private_key: str
    # Claves públicas del servidor («tipo base64»): solo se conecta si presenta una de ellas.
    host_keys: list[str]


@dataclass(frozen=True)
class Socks5Config:
    host: str
    port: int
    username: str | None
    password: str | None


def _host(value: str | None) -> str:
    """Nombre DNS o IP del VPS o del proxy (IPv6 con o sin corchetes)."""
    host = (value or "").strip().strip("[]").lower().rstrip(".")
    if not host:
        raise VpsConfigError("Falta el host")
    try:
        return str(ipaddress.ip_address(host))
    except ValueError:
        pass
    if not _HOST_RE.match(host):
        raise VpsConfigError("El host debe ser un nombre DNS o una IP")
    return host


def _port(value: int | None, protocol: str) -> int:
    port = DEFAULT_PORTS[protocol] if value is None else value
    if not isinstance(port, int) or not 0 < port < 65536:
        raise VpsConfigError("El puerto debe estar entre 1 y 65535")
    return port


def _has_passphrase(text: str) -> bool:
    """¿La clave privada está cifrada con una frase de paso? Se mira antes de cargarla: sin el
    módulo bcrypt, cryptography no distingue una clave OpenSSH cifrada de un tipo no admitido. En
    OpenSSH, el cifrado va en claro tras la cabecera «openssh-key-v1\\0» («none» = sin frase)."""
    if "ENCRYPTED" in text:  # PEM: «Proc-Type: 4,ENCRYPTED» o «BEGIN ENCRYPTED PRIVATE KEY».
        return True
    match = re.search(
        r"-----BEGIN OPENSSH PRIVATE KEY-----(.+?)-----END OPENSSH PRIVATE KEY-----", text, re.S
    )
    if not match:
        return False
    try:
        blob = base64.b64decode("".join(match.group(1).split()))
    except (binascii.Error, ValueError):
        return False
    magic = b"openssh-key-v1\0"
    if not blob.startswith(magic) or len(blob) < len(magic) + 4:
        return False
    size = int.from_bytes(blob[len(magic) : len(magic) + 4], "big")
    return blob[len(magic) + 4 : len(magic) + 4 + size] != b"none"


def _load_private_key(text: str) -> Any:
    if _has_passphrase(text):
        raise VpsConfigError(
            "La clave privada tiene frase de paso: usa una sin ella (ssh-keygen -N \"\")"
        )
    data = text.strip().encode() + b"\n"
    loader = (
        serialization.load_ssh_private_key
        if b"BEGIN OPENSSH PRIVATE KEY" in data
        else serialization.load_pem_private_key
    )
    try:
        return loader(data, password=None)
    except TypeError as e:
        # Cifrada sin frase de paso indicada (por si _has_passphrase no la reconoce).
        raise VpsConfigError(
            "La clave privada tiene frase de paso: usa una sin ella (ssh-keygen -N \"\")"
        ) from e
    except (ValueError, binascii.Error) as e:
        raise VpsConfigError("La clave privada no es válida (formato OpenSSH o PEM)") from e
    except UnsupportedAlgorithm as e:
        raise VpsConfigError("Tipo de clave no admitido: usa Ed25519, RSA o ECDSA") from e


def _private_key(text: str | None) -> str:
    """Valida la clave privada del cliente y la devuelve en formato OpenSSH (el que lee ssh)."""
    if not (text or "").strip():
        raise VpsConfigError("Falta la clave privada")
    key = _load_private_key(text or "")
    if isinstance(key, rsa.RSAPrivateKey) and key.key_size < 2048:
        raise VpsConfigError("La clave RSA debe tener al menos 2048 bits")
    if not isinstance(key, ed25519.Ed25519PrivateKey | rsa.RSAPrivateKey | ec.EllipticCurvePrivateKey):
        raise VpsConfigError("Tipo de clave no admitido: usa Ed25519, RSA o ECDSA")
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.OpenSSH,
        serialization.NoEncryption(),
    ).decode()


def client_public_key(private_key: str) -> str:
    """Clave pública del cliente (la que va en authorized_keys del VPS), en formato OpenSSH."""
    return (
        _load_private_key(private_key)
        .public_key()
        .public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH)
        .decode()
    )


def fingerprint(public_key: str) -> str:
    """Huella SHA256 de una clave pública OpenSSH («tipo base64»), como la muestra ssh-keygen -l."""
    blob = base64.b64decode(public_key.split()[1])
    return "SHA256:" + base64.b64encode(hashlib.sha256(blob).digest()).decode().rstrip("=")


def parse_host_keys(text: str | None) -> list[str]:
    """Claves públicas del servidor SSH. Admite la salida de `ssh-keyscan`, líneas de known_hosts
    o los ficheros /etc/ssh/ssh_host_*_key.pub: de cada línea se toma «tipo base64»."""
    keys: list[str] = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tokens = line.split()
        idx = next((i for i, t in enumerate(tokens[:-1]) if t in _SSH_HOST_KEY_TYPES), None)
        if idx is None:
            raise VpsConfigError(f"Línea de clave del servidor no válida: {line[:60]}")
        key = f"{tokens[idx]} {tokens[idx + 1]}"
        try:
            serialization.load_ssh_public_key(key.encode())
        except (ValueError, binascii.Error, TypeError) as e:
            raise VpsConfigError(f"Clave del servidor no válida: {line[:60]}") from e
        if key not in keys:
            keys.append(key)
    if not keys:
        raise VpsConfigError(
            "Falta la clave pública del servidor (la de /etc/ssh/ssh_host_ed25519_key.pub del VPS)"
        )
    if len(keys) > _MAX_HOST_KEYS:
        raise VpsConfigError(f"Como mucho {_MAX_HOST_KEYS} claves del servidor")
    return keys


def parse_ssh(
    host: str | None,
    port: int | None,
    username: str | None,
    private_key: str | None,
    host_key: str | None,
) -> SshConfig:
    user = (username or "").strip()
    if not _SSH_USER_RE.match(user):
        raise VpsConfigError("Usuario SSH no válido (letras, números, punto, guion y guion bajo)")
    if len(private_key or "") > CONFIG_MAX_CHARS or len(host_key or "") > CONFIG_MAX_CHARS:
        raise VpsConfigError("La configuración es demasiado larga")
    return SshConfig(
        host=_host(host),
        port=_port(port, "ssh"),
        username=user,
        private_key=_private_key(private_key),
        host_keys=parse_host_keys(host_key),
    )


def _socks_cred(value: str | None, label: str) -> str | None:
    if value is None or value == "":
        return None
    if not _SOCKS_CRED_RE.match(value) or _SOCKS_FORBIDDEN & set(value):
        raise VpsConfigError(
            f"{label} del SOCKS5 no válido: hasta 255 caracteres ASCII, sin espacios ni @ : # \\"
        )
    return value


def parse_socks5(
    host: str | None, port: int | None, username: str | None, password: str | None
) -> Socks5Config:
    user = _socks_cred(username, "Usuario")
    secret = _socks_cred(password, "Contraseña")
    if bool(user) != bool(secret):
        raise VpsConfigError("Indica usuario y contraseña, o ninguno de los dos")
    return Socks5Config(host=_host(host), port=_port(port, "socks5"), username=user, password=secret)


def build_config(
    protocol: str,
    *,
    config: str | None = None,
    host: str | None = None,
    port: int | None = None,
    username: str | None = None,
    password: str | None = None,
    private_key: str | None = None,
    host_key: str | None = None,
) -> str:
    """Valida los datos de un método y devuelve el texto que se guarda (cifrado): el fichero de
    wg-quick o el JSON de SSH o SOCKS5."""
    if protocol == "wireguard":
        parse_wireguard(config or "")
        return (config or "").strip() + "\n"
    if protocol == "ssh":
        cfg: SshConfig | Socks5Config = parse_ssh(host, port, username, private_key, host_key)
    elif protocol == "socks5":
        cfg = parse_socks5(host, port, username, password)
    else:
        raise VpsConfigError(f"Método desconocido: {protocol}")
    return json.dumps(asdict(cfg))


def load(conn: VpsConnection) -> WireGuardConfig | SshConfig | Socks5Config:
    """Config guardada, descifrada y validada otra vez. Lanza secrets.SecretsError si no se puede
    descifrar."""
    text = secrets.decrypt(conn.config)
    if conn.protocol == "wireguard":
        return parse_wireguard(text)
    data = json.loads(text)
    if conn.protocol == "ssh":
        return SshConfig(
            host=_host(data["host"]),
            port=_port(data["port"], "ssh"),
            username=data["username"],
            private_key=data["private_key"],
            host_keys=parse_host_keys("\n".join(data["host_keys"])),
        )
    if conn.protocol == "socks5":
        return parse_socks5(data["host"], data["port"], data["username"], data["password"])
    raise VpsConfigError(f"Método desconocido: {conn.protocol}")


async def get(db: AsyncSession) -> VpsConnection | None:
    return await db.get(VpsConnection, VPS_ID)


def _endpoint_text(host: str, port: int) -> str:
    return f"[{host}]:{port}" if ":" in host else f"{host}:{port}"


def summary(conn: VpsConnection | None) -> dict[str, Any]:
    """Lo que la API puede mostrar del VPS: nunca claves privadas, la precompartida ni contraseñas.
    Lo público (claves públicas y sus huellas) sirve para reconocer el VPS y comprobar la config."""
    if conn is None:
        return {"configured": False}
    cfg = load(conn)
    base = {"configured": True, "name": conn.name, "protocol": conn.protocol,
            "updated_at": conn.updated_at}
    if isinstance(cfg, WireGuardConfig):
        return {
            **base,
            "endpoint": _endpoint_text(cfg.endpoint_host, cfg.endpoint_port),
            "addresses": cfg.addresses,
            "public_key": cfg.public_key,
            "preshared_key": cfg.preshared_key is not None,
        }
    if isinstance(cfg, SshConfig):
        public = client_public_key(cfg.private_key)
        return {
            **base,
            "endpoint": _endpoint_text(cfg.host, cfg.port),
            "username": cfg.username,
            "client_public_key": public,
            "client_key_fingerprint": fingerprint(public),
            "host_key_fingerprints": [fingerprint(k) for k in cfg.host_keys],
        }
    return {
        **base,
        "endpoint": _endpoint_text(cfg.host, cfg.port),
        "username": cfg.username,
        "auth": cfg.username is not None,
    }


async def save(
    db: AsyncSession, name: str, config: str | None = None, *, protocol: str = "wireguard",
    **fields: Any,
) -> VpsConnection:
    """Guarda (o reemplaza) el VPS con el método indicado. `config` es el fichero de wg-quick;
    los demás métodos van en `fields` (host, port, username, password, private_key, host_key)."""
    stored = build_config(protocol, config=config, **fields)  # Valida antes de guardar.
    try:
        encrypted = secrets.encrypt(stored)
    except secrets.SecretsError as e:
        raise VpsConfigError(f"No se puede guardar cifrada: {e}") from e
    conn = await get(db)
    if conn is None:
        conn = VpsConnection(id=VPS_ID)
        db.add(conn)
    conn.name = name.strip()
    conn.protocol = protocol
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


async def _tunnel_env(conn: VpsConnection) -> dict[str, str]:
    """Variables del contenedor de salida según el método (las comprueba otra vez el lanzador)."""
    try:
        cfg = load(conn)
    except (secrets.SecretsError, VpsConfigError, ValueError, KeyError) as e:
        raise VpsUnavailableError(f"No se puede leer la config del VPS: {e}") from e
    if isinstance(cfg, WireGuardConfig):
        return await _gluetun_env(cfg)
    env = {"TDHQ_MODE": conn.protocol, "GW_HOST": cfg.host, "GW_PORT": str(cfg.port)}
    if isinstance(cfg, SshConfig):
        env["GW_USER"] = cfg.username
        env["SSH_PRIVATE_KEY_B64"] = base64.b64encode(cfg.private_key.encode()).decode()
        known_hosts = "".join(f"{k}\n" for k in cfg.host_keys)
        env["SSH_KNOWN_HOSTS_B64"] = base64.b64encode(known_hosts.encode()).decode()
    elif cfg.username and cfg.password:
        env["GW_USER"] = cfg.username
        env["GW_PASSWORD"] = cfg.password
    return env


async def _gluetun_env(wg: WireGuardConfig) -> dict[str, str]:
    """Variables del proveedor «custom» de gluetun. gluetun necesita la IP del endpoint: si la
    config trae un nombre, se resuelve aquí (es el VPS propio, no el objetivo)."""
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
        raise VpsUnavailableError(
            "No hay ningún VPS configurado (Configuración → VPS de salida)"
        )
    data = await _launcher(
        "POST", "/vps/ensure", json={"env": await _tunnel_env(conn)}, timeout=ENSURE_TIMEOUT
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
