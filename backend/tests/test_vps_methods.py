"""Métodos de salida SSH y SOCKS5 del VPS (vps_service): validación, guardado y variables de la
pasarela (capture/gateway)."""

import base64
import json

import pytest
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, rsa

from app.core import secrets
from app.services import vps_service
from app.services.vps_service import (
    VpsConfigError,
    build_config,
    fingerprint,
    parse_host_keys,
    parse_socks5,
    parse_ssh,
)


def openssh_private(key) -> str:
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.OpenSSH,
        serialization.NoEncryption(),
    ).decode()


def openssh_public(key) -> str:
    return (
        key.public_key()
        .public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH)
        .decode()
    )


CLIENT = ed25519.Ed25519PrivateKey.generate()
SERVER = ed25519.Ed25519PrivateKey.generate()
CLIENT_KEY = openssh_private(CLIENT)
SERVER_PUB = openssh_public(SERVER)


def ssh(**over):
    data = {
        "host": "vps.ejemplo.com",
        "port": None,
        "username": "tunnel",
        "private_key": CLIENT_KEY,
        "host_key": SERVER_PUB + " root@vps",
    }
    data.update(over)
    return parse_ssh(**data)


# --- SSH -----------------------------------------------------------------------------------------


def test_ssh_valido_con_puerto_por_defecto():
    cfg = ssh()
    assert (cfg.host, cfg.port, cfg.username) == ("vps.ejemplo.com", 22, "tunnel")
    assert cfg.host_keys == [SERVER_PUB]
    assert cfg.private_key.startswith("-----BEGIN OPENSSH PRIVATE KEY-----")


def test_ssh_admite_clave_pem_y_la_normaliza_a_openssh():
    pem = CLIENT.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    cfg = ssh(private_key=pem)
    assert cfg.private_key.startswith("-----BEGIN OPENSSH PRIVATE KEY-----")
    assert vps_service.client_public_key(cfg.private_key) == openssh_public(CLIENT)


def openssh_with_cipher(cipher: bytes) -> str:
    """Cabecera de una clave OpenSSH con el cifrado indicado (lo único que se mira para saber si
    tiene frase de paso; generar una cifrada de verdad necesita el módulo bcrypt)."""
    blob = b"openssh-key-v1\0" + len(cipher).to_bytes(4, "big") + cipher + b"\0" * 32
    body = base64.b64encode(blob).decode()
    return f"-----BEGIN OPENSSH PRIVATE KEY-----\n{body}\n-----END OPENSSH PRIVATE KEY-----\n"


@pytest.mark.parametrize(
    "key",
    [
        openssh_with_cipher(b"aes256-ctr"),
        "-----BEGIN RSA PRIVATE KEY-----\nProc-Type: 4,ENCRYPTED\n...\n-----END RSA PRIVATE KEY-----",
        "-----BEGIN ENCRYPTED PRIVATE KEY-----\nMII...\n-----END ENCRYPTED PRIVATE KEY-----",
    ],
)
def test_ssh_rechaza_clave_con_frase_de_paso(key):
    with pytest.raises(VpsConfigError, match="frase de paso"):
        ssh(private_key=key)


def test_clave_openssh_sin_frase_de_paso_no_se_confunde():
    assert not vps_service._has_passphrase(CLIENT_KEY)


def test_ssh_rechaza_rsa_corta():
    weak = rsa.generate_private_key(public_exponent=65537, key_size=1024)
    with pytest.raises(VpsConfigError, match="2048"):
        ssh(private_key=openssh_private(weak))


@pytest.mark.parametrize(
    ("over", "error"),
    [
        ({"private_key": ""}, "Falta la clave privada"),
        ({"private_key": "no es una clave"}, "clave privada"),
        ({"host_key": ""}, "clave pública del servidor"),
        ({"host_key": "ssh-ed25519 no-es-base64!!"}, "Clave del servidor"),
        ({"host_key": "basura"}, "Línea de clave"),
        ({"username": "-oProxyCommand=x"}, "Usuario SSH"),
        ({"username": "a b"}, "Usuario SSH"),
        ({"username": ""}, "Usuario SSH"),
        ({"host": ""}, "Falta el host"),
        ({"host": "vps\nforward"}, "host"),
        ({"host": "solo-una-etiqueta"}, "host"),
        ({"port": 0}, "puerto"),
        ({"port": 70000}, "puerto"),
    ],
)
def test_ssh_invalido(over, error):
    with pytest.raises(VpsConfigError, match=error):
        ssh(**over)


def test_claves_del_servidor_de_ssh_keyscan_y_known_hosts():
    other = openssh_public(ed25519.Ed25519PrivateKey.generate())
    text = f"""# vps.ejemplo.com:22 SSH-2.0-OpenSSH_9.6
vps.ejemplo.com {SERVER_PUB}
|1|abc=|def= {other}
{SERVER_PUB} duplicada
"""
    assert parse_host_keys(text) == [SERVER_PUB, other]


def test_huella_como_ssh_keygen():
    # ssh-keygen -l da SHA256:<base64 sin relleno> del blob de la clave.
    fp = fingerprint(SERVER_PUB)
    assert fp.startswith("SHA256:")
    assert not fp.endswith("=")
    assert len(fp) == len("SHA256:") + 43


def test_ssh_host_ipv6_entre_corchetes():
    assert ssh(host="[2001:db8::1]").host == "2001:db8::1"


# --- SOCKS5 --------------------------------------------------------------------------------------


def test_socks5_sin_autenticacion_y_puerto_por_defecto():
    cfg = parse_socks5("proxy.ejemplo.com", None, None, None)
    assert (cfg.host, cfg.port, cfg.username, cfg.password) == ("proxy.ejemplo.com", 1080, None, None)


def test_socks5_con_autenticacion():
    cfg = parse_socks5("203.0.113.5", 9050, "alice", "p!x%&*()=+y")
    assert (cfg.username, cfg.password) == ("alice", "p!x%&*()=+y")


@pytest.mark.parametrize(
    ("user", "password", "error"),
    [
        ("alice", None, "usuario y contraseña"),
        (None, "secreta", "usuario y contraseña"),
        ("alice", "con espacio", "Contraseña"),
        ("alice", "a@b", "Contraseña"),
        ("alice", "a:b", "Contraseña"),
        ("alice", "a#b", "Contraseña"),
        ("alice", "x\nforward / .", "Contraseña"),
        ("al:ice", "secreta", "Usuario"),
        ("alice", "x" * 256, "Contraseña"),
    ],
)
def test_socks5_credenciales_invalidas(user, password, error):
    with pytest.raises(VpsConfigError, match=error):
        parse_socks5("proxy.ejemplo.com", None, user, password)


# --- Guardado, resumen y variables de la pasarela -------------------------------------------------


def test_build_config_rechaza_metodo_desconocido():
    with pytest.raises(VpsConfigError, match="desconocido"):
        build_config("openvpn")


def test_build_config_guarda_json():
    stored = json.loads(build_config("socks5", host="proxy.ejemplo.com", port=1080))
    assert stored == {"host": "proxy.ejemplo.com", "port": 1080, "username": None, "password": None}


@pytest.fixture
def secret_key(monkeypatch):
    monkeypatch.setattr(secrets.settings, "secrets_encryption_key", Fernet.generate_key().decode())


async def test_ssh_guardado_resumen_y_variables(db, secret_key):
    conn = await vps_service.save(
        db,
        "VPS SSH",
        protocol="ssh",
        host="vps.ejemplo.com",
        port=2222,
        username="tunnel",
        private_key=CLIENT_KEY,
        host_key=SERVER_PUB,
    )
    assert conn.protocol == "ssh"
    assert secrets.is_encrypted(conn.config)
    assert "PRIVATE KEY" not in conn.config

    summary = vps_service.summary(conn)
    assert summary["endpoint"] == "vps.ejemplo.com:2222"
    assert summary["username"] == "tunnel"
    assert summary["client_public_key"] == openssh_public(CLIENT)
    assert summary["host_key_fingerprints"] == [fingerprint(SERVER_PUB)]
    assert "PRIVATE" not in json.dumps(summary, default=str)

    env = await vps_service._tunnel_env(conn)
    assert env["TDHQ_MODE"] == "ssh"
    assert (env["GW_HOST"], env["GW_PORT"], env["GW_USER"]) == ("vps.ejemplo.com", "2222", "tunnel")
    assert base64.b64decode(env["SSH_KNOWN_HOSTS_B64"]).decode() == SERVER_PUB + "\n"
    assert "OPENSSH PRIVATE KEY" in base64.b64decode(env["SSH_PRIVATE_KEY_B64"]).decode()


async def test_socks5_guardado_resumen_y_variables(db, secret_key):
    conn = await vps_service.save(
        db, "Proxy", protocol="socks5", host="proxy.ejemplo.com", username="alice",
        password="secreta",
    )
    summary = vps_service.summary(conn)
    assert summary["auth"] is True
    assert summary["endpoint"] == "proxy.ejemplo.com:1080"
    assert "secreta" not in json.dumps(summary, default=str)

    env = await vps_service._tunnel_env(conn)
    assert env == {
        "TDHQ_MODE": "socks5",
        "GW_HOST": "proxy.ejemplo.com",
        "GW_PORT": "1080",
        "GW_USER": "alice",
        "GW_PASSWORD": "secreta",
    }


async def test_cambiar_de_metodo_reemplaza_el_anterior(db, secret_key):
    await vps_service.save(
        db, "Proxy", protocol="socks5", host="proxy.ejemplo.com", username="a", password="b"
    )
    conn = await vps_service.save(
        db, "VPS", protocol="ssh", host="vps.ejemplo.com", username="tunnel",
        private_key=CLIENT_KEY, host_key=SERVER_PUB,
    )
    assert conn.protocol == "ssh"
    assert vps_service.summary(await vps_service.get(db))["protocol"] == "ssh"
