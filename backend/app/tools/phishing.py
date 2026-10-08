"""Análisis de phishing de una visita web (lo que devuelve el contenedor de captura): campos
sensibles de los formularios, adónde se envían los datos e indicadores de kit.

Funciones puras (sin red ni BD): se aplican en la herramienta «web» antes de guardar la captura.
No crean IOCs: el analista decide qué marcar.
"""

import re
from typing import Any
from urllib.parse import urlsplit

from app.services.takedown_service import registrable_domain

# Datos que pide un campo, por tipo, autocomplete o nombre / placeholder / etiqueta.
SENSITIVE: list[tuple[str, str, re.Pattern[str]]] = [
    ("password", "Contraseña", re.compile(r"pass|pwd|contrase|clave|\bpin\b", re.I)),
    ("card", "Tarjeta", re.compile(r"cc-?num|card.?num|tarjeta|\bpan\b|numero.?tarj", re.I)),
    ("cvv", "CVV", re.compile(r"cvv|cvc|csc|cc-csc|c[oó]digo.?seg", re.I)),
    ("expiry", "Caducidad", re.compile(r"cc-exp|expir|caduc|venc|\bexp\b|mm\s*/\s*(?:aa|yy)", re.I)),
    ("otp", "Código OTP/SMS", re.compile(r"otp|one-time|\bsms\b|2fa|token|c[oó]digo|verif", re.I)),
    ("id_document", "DNI/NIE", re.compile(r"\bdni\b|\bnie\b|\bnif\b|ssn|passport|pasaporte|document", re.I)),
    ("iban", "IBAN/cuenta", re.compile(r"iban|cuenta|account.?num", re.I)),
    ("email", "Correo", re.compile(r"e-?mail|correo", re.I)),
    ("phone", "Teléfono", re.compile(r"phone|tel[eé]f|m[oó]vil|mobile|\btel\b", re.I)),
    ("user", "Usuario", re.compile(r"user|usuario|login|\bid\b", re.I)),
]
SENSITIVE_LABELS = {k: label for k, label, _ in SENSITIVE}
# Los que delatan robo de credenciales o de datos de pago.
CRITICAL = {"password", "card", "cvv", "expiry", "otp", "id_document", "iban"}

INDICATOR_LABELS = {
    "telegram_bot": "Bot de Telegram",
    "telegram_chat": "Chat de Telegram",
    "webhook": "Webhook",
    "form_service": "Servicio de formularios",
    "backend_service": "Backend externo",
}


# Tipos de campo que no recogen datos personales (buscadores, casillas, selectores…).
_IGNORED_TYPES = {"search", "checkbox", "radio", "range", "color", "file", "date", "month", "week"}


def _field_kinds(field: dict[str, Any]) -> list[str]:
    ftype = str(field.get("type") or "")
    if ftype in _IGNORED_TYPES:
        return []
    if ftype == "password":
        return ["password"]
    if ftype == "email":
        return ["email"]
    if ftype == "tel":
        return ["phone"]
    text = " ".join(
        str(field.get(k) or "") for k in ("autocomplete", "name", "placeholder", "label")
    )
    for kind, _, pattern in SENSITIVE:
        if pattern.search(text):
            return [kind]
    return []


def _same_site(host: str | None, page_host: str) -> bool:
    if not host:
        return True
    return registrable_domain(host) == registrable_domain(page_host)


def analyze(raw: dict[str, Any] | None, page_url: str | None, host: str) -> dict[str, Any] | None:
    """Resumen para guardar con la captura y mostrar en la UI."""
    if not raw:
        return None
    page_host = urlsplit(page_url or "").hostname or host

    forms = []
    sensitive: set[str] = set()
    for f in raw.get("forms") or []:
        fields = []
        for fd in f.get("fields") or []:
            kinds = _field_kinds(fd)
            sensitive.update(kinds)
            fields.append({**fd, "kinds": kinds})
        action = str(f.get("action") or "")
        action_host = urlsplit(action).hostname
        forms.append(
            {
                "action": action,
                "method": f.get("method") or "get",
                "external": not _same_site(action_host, page_host),
                "fields": fields,
                "sensitive": sorted({k for fd in fields for k in fd["kinds"]}),
            }
        )
    loose = []
    for fd in raw.get("loose_fields") or []:
        kinds = _field_kinds(fd)
        sensitive.update(kinds)
        loose.append({**fd, "kinds": kinds})

    # Destinos de datos: peticiones que envían algo (POST/PUT) a otro sitio, y hosts de terceros.
    requests = raw.get("requests") or []
    third_party: dict[str, int] = {}
    data_destinations: dict[str, dict[str, Any]] = {}
    for r in requests:
        url = str(r.get("url") or "")
        rhost = urlsplit(url).hostname
        if not rhost or _same_site(rhost, page_host):
            continue
        third_party[rhost] = third_party.get(rhost, 0) + 1
        if str(r.get("method") or "").upper() in ("POST", "PUT"):
            data_destinations.setdefault(url, {"url": url, "method": r.get("method")})
    for f in forms:
        if f["external"] and f["action"]:
            data_destinations.setdefault(
                f["action"], {"url": f["action"], "method": f["method"].upper(), "form": True}
            )

    indicators = [
        {**i, "label": INDICATOR_LABELS.get(i.get("kind", ""), i.get("kind"))}
        for i in raw.get("indicators") or []
    ]
    return {
        "forms": forms,
        "loose_fields": loose,
        "sensitive": sorted(sensitive),
        "critical": sorted(sensitive & CRITICAL),
        "data_destinations": list(data_destinations.values())[:30],
        "third_party_hosts": sorted(third_party.items(), key=lambda kv: -kv[1])[:40],
        "indicators": indicators,
        "requests_seen": len(requests),
    }
