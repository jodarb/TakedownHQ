"""Cifrado de secretos (app/core/secrets.py) y config del VPS cifrada en la BD (vps_service)."""

import base64

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select

from app.core import secrets
from app.core.config import settings
from app.models.vps import VpsConnection
from app.services import vps_service

KEY_A = Fernet.generate_key().decode()
KEY_B = Fernet.generate_key().decode()


@pytest.fixture
def key(monkeypatch):
    """Fija la clave de cifrado del test (y la devuelve para cambiarla)."""

    def set_key(value: str | None) -> None:
        monkeypatch.setattr(settings, "secrets_encryption_key", value)

    set_key(KEY_A)
    return set_key


def wg_config() -> str:
    k = lambda n: base64.b64encode(bytes([n]) * 32).decode()  # noqa: E731
    return (
        f"[Interface]\nPrivateKey = {k(7)}\nAddress = 10.8.0.2/32\n\n"
        f"[Peer]\nPublicKey = {k(8)}\nEndpoint = 198.51.100.7:51820\n"
    )


# --- Módulo de cifrado ---------------------------------------------------------------------


def test_cifra_y_descifra(key):
    stored = secrets.encrypt("secreto")
    assert stored.startswith(secrets.PREFIX)
    assert "secreto" not in stored
    assert secrets.decrypt(stored) == "secreto"


def test_el_texto_sin_prefijo_es_de_antes_del_cifrado(key):
    assert secrets.decrypt("[Interface] en claro") == "[Interface] en claro"


def test_sin_clave_no_se_cifra(key):
    key(None)
    with pytest.raises(secrets.SecretsError, match="Falta SECRETS_ENCRYPTION_KEY"):
        secrets.encrypt("secreto")


def test_clave_no_valida(key):
    key("no-es-una-clave")
    with pytest.raises(secrets.SecretsError, match="no es una clave Fernet válida"):
        secrets.encrypt("secreto")


def test_con_otra_clave_no_se_descifra(key):
    stored = secrets.encrypt("secreto")
    key(KEY_B)
    with pytest.raises(secrets.SecretsError, match="No se puede descifrar"):
        secrets.decrypt(stored)


def test_valor_manipulado_no_se_descifra(key):
    stored = secrets.encrypt("secreto")
    tampered = stored[:-6] + ("A" if stored[-6] != "A" else "B") + stored[-5:]
    with pytest.raises(secrets.SecretsError):
        secrets.decrypt(tampered)


def test_rotacion_de_claves(key):
    old = secrets.encrypt("secreto")  # Con la clave A.
    key(f"{KEY_B},{KEY_A}")  # Nueva clave primero; la antigua sigue descifrando.
    assert secrets.decrypt(old) == "secreto"
    new = secrets.encrypt("secreto")
    key(KEY_B)
    assert secrets.decrypt(new) == "secreto"


# --- Config del VPS en la BD ---------------------------------------------------------------


async def stored_config(db) -> str:
    db.expire_all()
    return (await db.execute(select(VpsConnection.config))).scalar_one()


async def test_la_config_del_vps_se_guarda_cifrada(db, key):
    await vps_service.save(db, "VPS", wg_config())
    stored = await stored_config(db)
    assert stored.startswith(secrets.PREFIX)
    assert "PrivateKey" not in stored
    summary = vps_service.summary(await vps_service.get(db))
    assert summary["endpoint"] == "198.51.100.7:51820"


async def test_sin_clave_no_se_guarda_en_claro(db, key):
    key(None)
    with pytest.raises(vps_service.VpsConfigError, match="SECRETS_ENCRYPTION_KEY"):
        await vps_service.save(db, "VPS", wg_config())
    assert await vps_service.get(db) is None


async def test_el_worker_obtiene_la_clave_privada(db, key):
    await vps_service.save(db, "VPS", wg_config())
    env = await vps_service._gluetun_env(await vps_service.get(db))
    assert env["WIREGUARD_PRIVATE_KEY"] == base64.b64encode(bytes([7]) * 32).decode()


async def test_con_la_clave_cambiada_el_tunel_no_se_levanta(db, key):
    await vps_service.save(db, "VPS", wg_config())
    key(KEY_B)
    with pytest.raises(vps_service.VpsUnavailableError, match="No se puede leer la config"):
        await vps_service._gluetun_env(await vps_service.get(db))


async def test_config_antigua_en_claro_se_cifra(db, key):
    db.add(VpsConnection(name="VPS", protocol="wireguard", config=wg_config()))
    await db.commit()
    await vps_service.encrypt_legacy(db)
    stored = await stored_config(db)
    assert stored.startswith(secrets.PREFIX)
    assert secrets.decrypt(stored) == wg_config()


async def test_config_antigua_sin_clave_se_deja_y_se_sigue_leyendo(db, key):
    key(None)
    db.add(VpsConnection(name="VPS", protocol="wireguard", config=wg_config()))
    await db.commit()
    await vps_service.encrypt_legacy(db)
    assert await stored_config(db) == wg_config()
    assert vps_service.summary(await vps_service.get(db))["configured"]
