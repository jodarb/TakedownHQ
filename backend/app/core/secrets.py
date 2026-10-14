"""Cifrado de secretos guardados en la BD (hoy, la config de WireGuard del VPS de salida).

Fernet (AES-128-CBC + HMAC-SHA256, de `cryptography`): cifrado autenticado, así que un valor
manipulado en la BD no se descifra. La clave va en `SECRETS_ENCRYPTION_KEY` (.env), nunca en la BD.
Admite varias claves separadas por comas para rotarlas: cifra con la primera y descifra con
cualquiera.

Los valores cifrados llevan el prefijo `enc:v1:`. Uno sin prefijo es de antes del cifrado (texto en
claro): se lee tal cual y `vps_service.encrypt_legacy` lo cifra al arrancar.
"""

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from app.core.config import settings

PREFIX = "enc:v1:"
GENERATE_HINT = (
    'genera una con: python -c "from cryptography.fernet import Fernet; '
    'print(Fernet.generate_key().decode())"'
)


class SecretsError(Exception):
    """No hay clave, no es válida o no descifra el valor guardado."""


def _fernet() -> MultiFernet:
    keys = [k.strip() for k in (settings.secrets_encryption_key or "").split(",") if k.strip()]
    if not keys:
        raise SecretsError(f"Falta SECRETS_ENCRYPTION_KEY en .env ({GENERATE_HINT})")
    try:
        return MultiFernet([Fernet(k) for k in keys])
    except ValueError as e:
        raise SecretsError(
            f"SECRETS_ENCRYPTION_KEY no es una clave Fernet válida ({GENERATE_HINT})"
        ) from e


def is_encrypted(stored: str) -> bool:
    return stored.startswith(PREFIX)


def encrypt(plain: str) -> str:
    return PREFIX + _fernet().encrypt(plain.encode()).decode()


def decrypt(stored: str) -> str:
    """Valor en claro de lo guardado. Uno sin prefijo (de antes del cifrado) se devuelve tal cual."""
    if not is_encrypted(stored):
        return stored
    try:
        return _fernet().decrypt(stored.removeprefix(PREFIX).encode()).decode()
    except InvalidToken as e:
        raise SecretsError(
            "No se puede descifrar con SECRETS_ENCRYPTION_KEY: la clave cambió o el valor está "
            "dañado. Vuelve a guardar la configuración."
        ) from e
