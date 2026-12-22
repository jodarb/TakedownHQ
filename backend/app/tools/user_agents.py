"""User agents con los que se visita cada web (rotación) y comparación entre lo que ve cada uno.

La herramienta «Webs y capturas» (y la captura de una ruta descubierta) visita cada web con todos
los user agents: los de `DEFAULT_USER_AGENTS` y los que se añadan en Configuración → General
(`AppSettings.extra_user_agents`). El primero es el principal: su visita es la captura de la web y
la que se compara con la anterior para detectar cambios. Del resto solo se guarda una **variante**
(con su propia captura) si ve un contenido distinto del principal y de las variantes ya guardadas:
así se detecta el *cloaking* (kits que solo enseñan el phishing a móviles o lo esconden a los bots).
"""

import re
from typing import Any
from urllib.parse import urlsplit, urlunsplit

# Valores por defecto. Mantener las versiones razonablemente al día: un navegador muy antiguo
# también llama la atención de los kits. El primero es el principal.
DEFAULT_USER_AGENTS: tuple[dict[str, Any], ...] = (
    {
        "label": "Chrome · Windows",
        "user_agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/143.0.0.0 Safari/537.36"
        ),
        "mobile": False,
    },
    {
        "label": "Safari · iPhone",
        "user_agent": (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 18_6 like Mac OS X) AppleWebKit/605.1.15 "
            "(KHTML, like Gecko) Version/26.0 Mobile/15E148 Safari/604.1"
        ),
        "mobile": True,
    },
    {
        "label": "Chrome · Android",
        "user_agent": (
            "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/143.0.0.0 Mobile Safari/537.36"
        ),
        "mobile": True,
    },
    {
        "label": "Googlebot",
        "user_agent": "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
        "mobile": False,
    },
)

# Límites de los añadidos en la configuración (los mismos en el lanzador y en la UI).
MAX_EXTRA = 10
LABEL_MAX = 60
UA_MIN = 10
UA_MAX = 512
# El user agent va en la cabecera HTTP: solo ASCII imprimible. La etiqueta solo se muestra: sin
# caracteres de control.
UA_RE = re.compile(r"^[\x20-\x7e]+$")
LABEL_RE = re.compile(r"^[^\x00-\x1f\x7f]+$")

# Comparación entre visitas (también la usa web_capture_service.compare entre capturas).
VISUAL_THRESHOLD = 10  # de 64 bits
VISUAL_SUPPORT = 5
# Distancia del simhash del texto visible a partir de la cual el texto es otro (de 64 bits). Dos
# versiones de la misma página (menús de móvil, banners) suelen quedar muy por debajo.
TEXT_THRESHOLD = 16


def resolve(extra: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Los de por defecto y, detrás, los añadidos en la configuración (sin repetir etiqueta ni
    user agent)."""
    result = [dict(ua) for ua in DEFAULT_USER_AGENTS]
    labels = {ua["label"].lower() for ua in result}
    strings = {ua["user_agent"] for ua in result}
    for ua in extra or []:
        label = str(ua.get("label") or "").strip()
        string = str(ua.get("user_agent") or "").strip()
        if not label or not string or label.lower() in labels or string in strings:
            continue
        labels.add(label.lower())
        strings.add(string)
        result.append({"label": label, "user_agent": string, "mobile": bool(ua.get("mobile"))})
    return result


def hamming(a: str | None, b: str | None) -> int | None:
    if not a or not b:
        return None
    return (int(a, 16) ^ int(b, 16)).bit_count()


def norm_url(url: str | None) -> str | None:
    if not url:
        return None
    p = urlsplit(url)
    return urlunsplit((p.scheme, p.netloc.lower(), p.path.rstrip("/") or "/", p.query, ""))


def differences(base: dict[str, Any], other: dict[str, Any]) -> list[str]:
    """Qué ve `other` distinto de `base` (dos visitas a la misma web con distinto user agent, en
    el formato del runner: `status`, `final_url`…). Vacío = mismo contenido.

    El aspecto solo se compara entre visitas del mismo tipo de dispositivo (una web adaptable se ve
    distinta en móvil aunque el contenido sea el mismo); el texto, con un simhash que aguanta las
    diferencias de menús y banners."""
    reachable = bool(other.get("reachable"))
    if bool(base.get("reachable")) != reachable:
        return ["Responde" if reachable else "No responde"]
    if not reachable:
        return []
    reasons: list[str] = []
    if norm_url(base.get("final_url")) != norm_url(other.get("final_url")):
        reasons.append(f"URL final: {other.get('final_url')}")
    if base.get("status") != other.get("status"):
        reasons.append(f"Código HTTP: {base.get('status')} → {other.get('status')}")
    if (base.get("title") or "") != (other.get("title") or ""):
        reasons.append(f"Título: «{other.get('title') or ''}»")
    critical = _critical(other) - _critical(base)
    if critical:
        reasons.append(f"Pide además: {', '.join(sorted(critical))}")
    missing = _critical(base) - _critical(other)
    if missing:
        reasons.append(f"No pide: {', '.join(sorted(missing))}")
    if _indicators(other) - _indicators(base):
        reasons.append("Indicadores de kit distintos")
    text = hamming(base.get("text_simhash"), other.get("text_simhash"))
    if text is not None and text >= TEXT_THRESHOLD:
        reasons.append(f"Texto distinto (distancia {text}/64)")
    if bool(base.get("mobile")) == bool(other.get("mobile")):
        distance = hamming(base.get("visual_hash"), other.get("visual_hash"))
        if distance is not None and distance >= VISUAL_THRESHOLD:
            reasons.append(f"Aspecto visual (distancia {distance}/64)")
    return reasons


def _critical(visit: dict[str, Any]) -> set[str]:
    return set((visit.get("analysis") or {}).get("critical") or [])


def _indicators(visit: dict[str, Any]) -> set[str]:
    return {
        f"{i.get('kind')}:{i.get('value')}"
        for i in (visit.get("analysis") or {}).get("indicators") or []
    }


def distinct_variants(primary: dict[str, Any], variants: list[dict[str, Any]]) -> list[dict]:
    """Las visitas con otros user agents que merece la pena guardar: las que ven algo distinto del
    principal y de las ya elegidas (si el iPhone y el Android ven el mismo kit, basta con una). Cada
    una lleva en `differences` lo que la distingue del principal."""
    chosen: list[dict[str, Any]] = []
    for variant in variants:
        reasons = differences(primary, variant)
        if not reasons or any(not differences(c, variant) for c in chosen):
            continue
        chosen.append({**variant, "differences": reasons})
    return chosen
