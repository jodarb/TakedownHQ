"""Generación de dominios parecidos (typosquatting) a un dominio oficial.

Variantes del nombre (la etiqueta principal del dominio registrado, sin el sufijo) con las técnicas
habituales: omisión, repetición, transposición, sustitución e inserción por teclas vecinas, vocales
cambiadas, homoglifos ASCII («rn» por «m», «0» por «o»…) e IDN (letras cirílicas o griegas que se
ven iguales), guiones, puntos (subdominio), bitsquatting, letras añadidas al final, palabras
añadidas y cambio de TLD. Inspirado en dnstwist; sin dependencias.

Solo genera nombres válidos (letras, dígitos y guiones, de 1 a 63 caracteres, sin guion al
principio ni al final). Los IDN se devuelven en punycode (`xn--…`) con su forma Unicode aparte.
"""

from dataclasses import dataclass
from typing import Any

import dns.rdatatype
import dns.resolver
import httpx

from app.core.config import settings
from app.tools import rdap
from app.tools.base import ToolError
from app.tools.domains import registrable_domain
from app.tools.whois import _event, _parse_date, fetch_domain

# Técnica → etiqueta en la UI.
FUZZERS = {
    "omission": "Letra omitida",
    "repetition": "Letra repetida",
    "transposition": "Letras intercambiadas",
    "replacement": "Tecla vecina",
    "insertion": "Tecla vecina añadida",
    "vowel_swap": "Vocal cambiada",
    "homoglyph": "Homoglifo",
    "idn": "Homoglifo IDN",
    "hyphenation": "Guion añadido",
    "subdomain": "Punto añadido",
    "bitsquatting": "Bitsquatting",
    "addition": "Letra añadida al final",
    "dictionary": "Palabra añadida",
    "tld_swap": "Otro TLD",
}

# Teclas vecinas en un teclado QWERTY (también el español: la ñ no cabe en un dominio ASCII).
_KEYBOARD = {
    "1": "2q",
    "2": "3wq1",
    "3": "4ew2",
    "4": "5re3",
    "5": "6tr4",
    "6": "7yt5",
    "7": "8uy6",
    "8": "9iu7",
    "9": "0oi8",
    "0": "po9",
    "q": "12wa",
    "w": "3esaq2",
    "e": "4rdsw3",
    "r": "5tfde4",
    "t": "6ygfr5",
    "y": "7uhgt6",
    "u": "8ijhy7",
    "i": "9okju8",
    "o": "0plki9",
    "p": "lo0",
    "a": "qwsz",
    "s": "edxzaw",
    "d": "rfcxse",
    "f": "tgvcdr",
    "g": "yhbvft",
    "h": "ujnbgy",
    "j": "ikmnhu",
    "k": "olmji",
    "l": "kop",
    "z": "asx",
    "x": "zsdc",
    "c": "xdfv",
    "v": "cfgb",
    "b": "vghn",
    "n": "bhjm",
    "m": "njk",
}

_VOWELS = "aeiou"
_LABEL_CHARS = frozenset("abcdefghijklmnopqrstuvwxyz0123456789-")

# Homoglifos ASCII: una letra (o dos) que se confunde con otra.
_ASCII_GLYPHS = {
    "a": ["4"],
    "b": ["d", "lb"],
    "c": ["e"],
    "d": ["b", "cl"],
    "e": ["c", "3"],
    "g": ["q", "9"],
    "h": ["lh"],
    "i": ["1", "l", "j"],
    "k": ["lc"],
    "l": ["1", "i"],
    "m": ["rn", "nn"],
    "n": ["m", "r"],
    "o": ["0"],
    "q": ["g"],
    "s": ["5"],
    "t": ["7"],
    "u": ["v"],
    "v": ["u"],
    "w": ["vv"],
    "z": ["2"],
}
# Dígrafos que se leen como una letra.
_ASCII_DIGRAPHS = {"rn": "m", "vv": "w", "cl": "d", "nn": "m"}

# Homoglifos IDN: letras de otros alfabetos idénticas a una latina.
_IDN_GLYPHS = {
    "a": ["а"],
    "c": ["с"],
    "e": ["е"],
    "i": ["і"],
    "j": ["ј"],
    "o": ["о", "ο"],
    "p": ["р"],
    "s": ["ѕ"],
    "x": ["х"],
    "y": ["у"],
    "h": ["һ"],
    "k": ["κ"],
    "n": ["ո"],
}

# Palabras que se suelen añadir a la marca en dominios de phishing.
DICTIONARY = (
    "login",
    "secure",
    "seguro",
    "online",
    "app",
    "web",
    "acceso",
    "clientes",
    "cliente",
    "soporte",
    "support",
    "verify",
    "verificar",
    "cuenta",
    "account",
    "banca",
    "bank",
    "pago",
    "pagos",
    "pay",
    "info",
    "es",
    "esp",
    "spain",
    "mail",
    "portal",
    "update",
    "my",
    "mi",
    "help",
    "ayuda",
    "service",
    "servicio",
    "auth",
    "id",
    "net",
    "oficial",
    "promo",
)

# TLD habituales en campañas (y los genéricos): se prueban en lugar del oficial.
TLDS = (
    "com",
    "net",
    "org",
    "es",
    "eu",
    "info",
    "biz",
    "online",
    "site",
    "top",
    "xyz",
    "shop",
    "store",
    "app",
    "click",
    "link",
    "live",
    "club",
    "vip",
    "icu",
    "cc",
    "co",
    "io",
    "me",
    "pro",
    "support",
    "help",
    "services",
    "website",
    "space",
    "fun",
    "tech",
    "cloud",
    "page",
    "digital",
    "network",
    "world",
    "life",
    "today",
    "com.es",
    "com.co",
    "pt",
    "fr",
    "it",
    "de",
)


@dataclass(frozen=True)
class Variant:
    domain: str  # ASCII (punycode en los IDN)
    fuzzer: str
    unicode: str | None = None  # Forma Unicode de los IDN


def _valid_label(label: str) -> bool:
    if not 1 <= len(label) <= 63 or label.startswith("-") or label.endswith("-"):
        return False
    if label[2:4] == "--" and not label.startswith("xn--"):
        return False
    return all(c.isascii() and (c.isalnum() or c == "-") for c in label)


def split_domain(domain: str) -> tuple[str, str]:
    """(nombre, sufijo): «bancoejemplo» y «es» de «www.bancoejemplo.es»."""
    registrable = registrable_domain(domain.lower().rstrip("."))
    name, _, suffix = registrable.partition(".")
    return name, suffix


def _omission(n: str):
    return {n[:i] + n[i + 1 :] for i in range(len(n))}


def _repetition(n: str):
    return {n[:i] + c + n[i:] for i, c in enumerate(n) if c.isalnum()}


def _transposition(n: str):
    return {n[:i] + n[i + 1] + n[i] + n[i + 2 :] for i in range(len(n) - 1) if n[i] != n[i + 1]}


def _replacement(n: str):
    return {n[:i] + k + n[i + 1 :] for i, c in enumerate(n) for k in _KEYBOARD.get(c, "")}


def _insertion(n: str):
    out = set()
    for i, c in enumerate(n):
        for k in _KEYBOARD.get(c, ""):
            out.add(n[:i] + k + n[i:])
            out.add(n[: i + 1] + k + n[i + 1 :])
    return out


def _vowel_swap(n: str):
    return {n[:i] + v + n[i + 1 :] for i, c in enumerate(n) if c in _VOWELS for v in _VOWELS}


def _homoglyph(n: str):
    out = {n[:i] + g + n[i + 1 :] for i, c in enumerate(n) for g in _ASCII_GLYPHS.get(c, [])}
    for digraph, letter in _ASCII_DIGRAPHS.items():
        start = n.find(digraph)
        while start != -1:
            out.add(n[:start] + letter + n[start + 2 :])
            start = n.find(digraph, start + 1)
    return out


def _idn(n: str) -> set[str]:
    # Una sola letra cambiada: con más, el nombre ya no se confunde y crecen las combinaciones.
    return {n[:i] + g + n[i + 1 :] for i, c in enumerate(n) for g in _IDN_GLYPHS.get(c, [])}


def _hyphenation(n: str):
    return {n[:i] + "-" + n[i:] for i in range(1, len(n))}


def _subdomain(n: str):
    return {n[:i] + "." + n[i:] for i in range(1, len(n)) if n[i - 1] != "-" and n[i] != "-"}


def _bitsquatting(n: str):
    out = set()
    for i, c in enumerate(n):
        for bit in range(8):
            flipped = chr(ord(c) ^ (1 << bit))
            if flipped in _LABEL_CHARS:
                out.add(n[:i] + flipped + n[i + 1 :])
    return out


def _addition(n: str):
    return {n + c for c in "abcdefghijklmnopqrstuvwxyz0123456789"}


def _dictionary(n: str):
    out = set()
    for word in DICTIONARY:
        out |= {n + word, word + n, f"{n}-{word}", f"{word}-{n}"}
    return out


# Orden: de las que más se usan en campañas reales a las más ruidosas. Si se llega al límite, se
# recortan las últimas.
_NAME_FUZZERS = {
    "homoglyph": _homoglyph,
    "omission": _omission,
    "repetition": _repetition,
    "transposition": _transposition,
    "vowel_swap": _vowel_swap,
    "hyphenation": _hyphenation,
    "dictionary": _dictionary,
    "replacement": _replacement,
    "addition": _addition,
    "subdomain": _subdomain,
    "insertion": _insertion,
    "bitsquatting": _bitsquatting,
}


def generate(domain: str, limit: int = 3000) -> list[Variant]:
    """Variantes de `domain`, sin repetir y sin el propio dominio, hasta `limit`. Cada variante
    lleva la primera técnica que la genera (cambio de TLD, IDN y luego el orden de
    `_NAME_FUZZERS`)."""
    name, suffix = split_domain(domain)
    if not name or not suffix:
        return []
    original = f"{name}.{suffix}"
    seen: dict[str, Variant] = {}

    def add(candidate: str, fuzzer: str, unicode: str | None = None) -> None:
        if candidate == original or candidate in seen:
            return
        labels = candidate.split(".")
        if all(_valid_label(label) for label in labels):
            seen[candidate] = Variant(candidate, fuzzer, unicode)

    for tld in TLDS:
        if tld != suffix:
            add(f"{name}.{tld}", "tld_swap")
    for candidate in sorted(_idn(name)):
        try:
            ascii_name = candidate.encode("idna").decode("ascii")
        except UnicodeError:
            continue
        add(f"{ascii_name}.{suffix}", "idn", f"{candidate}.{suffix}")
    for fuzzer, fn in _NAME_FUZZERS.items():
        for candidate in sorted(fn(name)):
            add(f"{candidate}.{suffix}", fuzzer)
    variants = list(seen.values())
    return variants[:limit]


# --- Comprobación -------------------------------------------------------------------------

DNS_LIFETIME = 6.0


def resolver() -> dns.resolver.Resolver:
    """Resolver con los públicos de la configuración (nunca el de la red local)."""
    r = dns.resolver.Resolver(configure=False)
    r.nameservers = settings.dns_resolvers
    r.lifetime = DNS_LIFETIME
    return r


def _values(res: dns.resolver.Resolver, name: str, rtype: str) -> list[str]:
    answer = res.resolve(name, rtype, raise_on_no_answer=False)
    wanted = dns.rdatatype.from_text(rtype)
    return sorted(
        {
            r.to_text().rstrip(".").lower()
            for rrset in answer.response.answer
            for r in rrset
            if r.rdtype == wanted
        }
    )


def check_dns(res: dns.resolver.Resolver, domain: str) -> dict[str, Any]:
    """Lo que dice el DNS de la variante: registrada (el DNS la conoce: no da NXDOMAIN), IPs, NS y
    MX. Lanza `dns.exception.DNSException` si no se puede saber (timeout, SERVFAIL)."""
    try:
        ns = _values(res, domain, "NS")
    except dns.resolver.NXDOMAIN:
        return {
            "registered": False,
            "resolves": False,
            "has_mx": False,
            "ips": [],
            "ns": [],
            "mx": [],
        }
    ips = _values(res, domain, "A") + _values(res, domain, "AAAA")
    mx = [m.split(" ", 1)[-1] for m in _values(res, domain, "MX")]
    # Un MX nulo («0 .», RFC 7505) dice que no recibe correo.
    mx = sorted(m for m in mx if m and m != ".")
    return {
        "registered": True,
        "resolves": bool(ips),
        "has_mx": bool(mx),
        "ips": ips[:20],
        "ns": ns[:10],
        "mx": mx[:10],
    }


def check_rdap(client: httpx.Client, domain: str) -> dict[str, Any]:
    """Creación y registrador por RDAP; vacío si el TLD no tiene RDAP o no responde."""
    try:
        _, _, data = fetch_domain(client, registrable_domain(domain))
    except (ToolError, httpx.HTTPError, ValueError):
        return {}
    entity = rdap.find_entity(data.get("entities", []), "registrar")
    registrar = (rdap.vcard(entity, "fn") or entity.get("handle")) if entity else None
    return {
        "whois_created_at": _parse_date(_event(data, "registration")),
        "registrar": registrar.strip()[:255] if registrar else None,
    }
