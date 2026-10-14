"""Parser del fichero de wg-quick para la salida por el VPS (vps_service.parse_wireguard)."""

import base64

import pytest

from app.services.vps_service import CONFIG_MAX_CHARS, VpsConfigError, parse_wireguard


def key(n: int) -> str:
    """Clave WireGuard de prueba (32 bytes en base64)."""
    return base64.b64encode(bytes([n]) * 32).decode()


PRIVATE, PUBLIC, PSK = key(1), key(2), key(3)


def config(interface: str = "", peer: str = "", *, address: str = "10.8.0.2/32") -> str:
    return f"""
# Cliente generado por el VPS
[Interface]
PrivateKey = {PRIVATE}
Address = {address}
DNS = 1.1.1.1
{interface}

[Peer]
PublicKey = {PUBLIC}
AllowedIPs = 0.0.0.0/0, ::/0
Endpoint = vps.ejemplo.com:51820
{peer}
"""


def test_config_valida():
    wg = parse_wireguard(config(peer=f"PresharedKey = {PSK}", interface="MTU = 1420"))
    assert wg.private_key == PRIVATE
    assert wg.public_key == PUBLIC
    assert wg.preshared_key == PSK
    assert wg.addresses == ["10.8.0.2/32"]
    assert (wg.endpoint_host, wg.endpoint_port) == ("vps.ejemplo.com", 51820)
    assert wg.mtu == 1420


def test_opcionales_ausentes():
    wg = parse_wireguard(config())
    assert wg.preshared_key is None
    assert wg.mtu is None


def test_claves_y_secciones_sin_distinguir_mayusculas_y_con_comentarios():
    text = config().replace("[Interface]", "[INTERFACE]  # cliente").replace("PrivateKey", "privatekey")
    assert parse_wireguard(text).private_key == PRIVATE


def test_con_ipv4_e_ipv6_solo_se_quedan_las_ipv4():
    wg = parse_wireguard(config(address="10.8.0.2/32, fd00::2/128"))
    assert wg.addresses == ["10.8.0.2/32"]


def test_solo_ipv6_se_mantiene():
    wg = parse_wireguard(config(address="fd00::2/128"))
    assert wg.addresses == ["fd00::2/128"]


def test_endpoint_ipv6_entre_corchetes():
    wg = parse_wireguard(config().replace("vps.ejemplo.com:51820", "[2001:db8::1]:51820"))
    assert (wg.endpoint_host, wg.endpoint_port) == ("2001:db8::1", 51820)


@pytest.mark.parametrize(
    ("text", "error"),
    [
        (config().replace("[Interface]", "[Otra]"), r"\[Interface\]"),
        (config() + f"\n[Peer]\nPublicKey = {PUBLIC}\nEndpoint = otro:1\n", r"un \[Peer\]"),
        (config().replace(f"PrivateKey = {PRIVATE}", ""), "PrivateKey"),
        (config().replace("Address = 10.8.0.2/32", ""), "Address"),
        (config().replace("Endpoint = vps.ejemplo.com:51820", ""), "Endpoint"),
        (config().replace(PUBLIC, base64.b64encode(b"corta").decode()), "PublicKey"),
        (config().replace(PRIVATE, "no-es-base64!!"), "PrivateKey"),
        (config().replace(":51820", ""), "host:puerto"),
        (config().replace(":51820", ":70000"), "host:puerto"),
        (config(interface="MTU = 9000"), "MTU"),
        (config(address="no-es-una-ip"), "CIDR"),
        ("Clave = valor fuera de sección\n" + config(), "Línea no válida"),
        ("x" * (CONFIG_MAX_CHARS + 1), "demasiado larga"),
    ],
    ids=[
        "sin-interface",
        "dos-peers",
        "sin-private-key",
        "sin-address",
        "sin-endpoint",
        "clave-longitud-incorrecta",
        "clave-no-base64",
        "endpoint-sin-puerto",
        "endpoint-puerto-fuera-de-rango",
        "mtu-fuera-de-rango",
        "address-no-valida",
        "linea-fuera-de-seccion",
        "demasiado-larga",
    ],
)
def test_config_no_valida(text, error):
    with pytest.raises(VpsConfigError, match=error):
        parse_wireguard(text)
