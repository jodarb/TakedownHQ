"""Expansión de acortadores, solo para URLs y sin red.

Si el host de la URL es un acortador de la lista editable (`tool_wordlists`, un dominio por línea
que cubre también sus subdominios), da su destino final a partir de la cadena de redirecciones de
la última captura de «Webs y capturas» de la URL (el worker la pasa en `params["capture"]`). No
visita nada: si no hay captura, pide lanzar «Webs y capturas».

No da de alta el destino: la UI propone registrarlo como activo URL con un botón.

En dominios no aplica: un acortador solo tiene destino con la ruta del enlace.
"""

from typing import Any
from urllib.parse import urlsplit

from app.models.asset import AssetType
from app.tools.base import AssetSnapshot, DefaultConfig, Tool, ToolResult
from app.tools.domains import in_domains, target_host


def _clean(entry: str) -> str:
    return entry.strip().lower().lstrip("*.").rstrip(".").split("/")[0]


def shortener_of(host: str | None, shorteners: list[str]) -> str | None:
    """Acortador de la lista que cubre `host` (él mismo o un dominio padre), si lo hay."""
    if not host:
        return None
    return in_domains(host, [d for d in (_clean(s) for s in shorteners) if d])


def _same_url(a: str | None, b: str | None) -> bool:
    if not a or not b:
        return False
    return a.rstrip("/") == b.rstrip("/")


def expand(value: str, capture: dict[str, Any] | None) -> dict[str, Any]:
    """Destino final y saltos de la captura de la URL. Sin captura, `needs_capture`."""
    if not capture:
        return {
            "needs_capture": True,
            "note": "Sin captura de la URL: lanza «Webs y capturas» y vuelve a ejecutarla",
        }
    chain = capture.get("redirect_chain") or []
    final = capture.get("final_url") or (chain[-1].get("url") if chain else None)
    result: dict[str, Any] = {
        "captured_at": capture.get("captured_at"),
        "hops": [
            f"{hop.get('status') or '—'} · {hop.get('url')}" for hop in chain if hop.get("url")
        ],
    }
    if not capture.get("reachable") and not final:
        result["note"] = "La última captura no obtuvo respuesta: no se conoce el destino"
        return result
    if not final or _same_url(final, value):
        result["note"] = "La última captura no redirige a otro sitio"
        return result
    result["destination"] = final
    result["destination_host"] = (urlsplit(final).hostname or "").lower() or None
    return result


class ShortenerTool(Tool):
    key = "shortener"
    name = "Expansión de acortadores"
    description = (
        "Si la URL es de un acortador (bit.ly, t.co, cutt.ly…), muestra a dónde lleva a partir de "
        "las redirecciones de la última captura de «Webs y capturas», y propone dar de alta el "
        "destino como activo. No sale a la red. La lista de acortadores se edita aquí."
    )
    asset_types = frozenset({AssetType.URL})
    default_config = DefaultConfig(enabled=True)
    needs_wordlist = True
    wordlist_noun = "acortadores"
    needs_last_capture = True
    criteria = (
        "Es un acortador si el host de la URL es uno de la lista o un subdominio suyo.",
        "El destino es la URL final de la última captura de la propia URL (tras las redirecciones "
        "HTTP, JavaScript y meta). Sin captura, hay que lanzar antes «Webs y capturas».",
        "No da de alta el destino: lo propone para que el analista lo registre.",
    )

    def run(
        self, asset: AssetSnapshot, settings: dict[str, Any], params: dict[str, Any]
    ) -> ToolResult:
        host = target_host(asset.type, asset.value)
        matched = shortener_of(host, params.get("paths") or [])
        output: dict[str, Any] = {"host": host, "is_shortener": bool(matched)}
        if matched:
            output["shortener"] = matched
        else:
            output["note"] = "El host no está en la lista de acortadores"
            return ToolResult(output=output)
        output.update(expand(asset.value, params.get("capture")))
        return ToolResult(output=output)
