"""Datos fijos de proveedores que usan las herramientas y el motor de vías.

Los canales de takedown y las reglas para reconocer proveedores están en el catálogo
(tabla `providers`, editable en la UI). Aquí solo queda lo que necesitan las herramientas, que no
acceden a la BD (ASN de CDN conocidos), y los canales de escalado genéricos.
"""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class Channel:
    kind: Literal["email", "form", "phone", "web"]
    value: str
    label: str


# ASN → CDN o proxy inverso. La herramienta Hosting marca así las IPs que ocultan el hosting real.
# El motor de vías también trata como CDN a los proveedores del catálogo con tipo «cdn».
CDN_BY_ASN: dict[int, str] = {
    13335: "Cloudflare",
    209242: "Cloudflare",
    54113: "Fastly",
    20940: "Akamai",
    16625: "Akamai",
    21342: "Akamai",
    19551: "Imperva (Incapsula)",
    30148: "Sucuri",
    60068: "CDN77",
    22822: "Edgio",
}

ICANN_COMPLAINT = Channel(
    "form",
    "https://www.icann.org/compliance/complaint",
    "Queja ante ICANN Compliance (si un registrador de gTLD no atiende el abuso)",
)


IANA_TLD_PREFIX = "https://www.iana.org/domains/root/db/"


def iana_tld_page(tld: str) -> Channel:
    return Channel(
        "web",
        f"{IANA_TLD_PREFIX}{tld}.html",
        f"Ficha del TLD .{tld} en IANA (operador del registro y contactos)",
    )
