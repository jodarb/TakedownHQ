"""Capturas web: comparación entre visitas para detectar cambios, y consultas.

Una web «cambia» respecto a la captura anterior del mismo host si:
- cambia su disponibilidad (deja de responder o vuelve a responder), o
- cambia la URL final (otra redirección) o el código HTTP, o
- cambia el título, o
- el aspecto cambia de forma apreciable (distancia del hash perceptual ≥ VISUAL_THRESHOLD), o
- cambia el texto visible y además el aspecto cambia algo (≥ VISUAL_SUPPORT).
Un hash exacto del HTML daría falsos positivos en cada visita (tokens, fechas, anuncios).
"""

import uuid
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.web_capture import WebCapture

VISUAL_THRESHOLD = 10  # de 64 bits
VISUAL_SUPPORT = 5


def _hamming(a: str | None, b: str | None) -> int | None:
    if not a or not b:
        return None
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def _norm_url(url: str | None) -> str | None:
    if not url:
        return None
    p = urlsplit(url)
    return urlunsplit((p.scheme, p.netloc.lower(), p.path.rstrip("/") or "/", p.query, ""))


def compare(prev: WebCapture | None, cur: dict[str, Any]) -> tuple[bool, str | None]:
    """(¿cambió?, resumen) de la visita `cur` respecto a la captura anterior del mismo host."""
    if prev is None:
        return False, None
    reachable = bool(cur.get("reachable"))
    if prev.reachable != reachable:
        return True, "Vuelve a responder" if reachable else "Deja de responder"
    if not reachable:
        return False, None

    reasons: list[str] = []
    if _norm_url(prev.final_url) != _norm_url(cur.get("final_url")):
        reasons.append(f"URL final: {prev.final_url} → {cur.get('final_url')}")
    if prev.status_code != cur.get("status"):
        reasons.append(f"Código HTTP: {prev.status_code} → {cur.get('status')}")
    if (prev.title or "") != (cur.get("title") or ""):
        reasons.append(f"Título: «{prev.title or ''}» → «{cur.get('title') or ''}»")
    distance = _hamming(prev.visual_hash, cur.get("visual_hash"))
    if distance is not None and distance >= VISUAL_THRESHOLD:
        reasons.append(f"Aspecto visual (distancia {distance}/64)")
    text_changed = prev.text_hash != cur.get("text_hash")
    if text_changed and distance is not None and VISUAL_SUPPORT <= distance < VISUAL_THRESHOLD:
        reasons.append(f"Contenido de texto (y aspecto, distancia {distance}/64)")
    if not reasons:
        return False, None
    return True, "Cambió: " + "; ".join(reasons)


async def latest_for(
    db: AsyncSession, asset_id: uuid.UUID, host: str, path: str | None
) -> WebCapture | None:
    """Última captura del host (y, si se indica, de esa ruta descubierta). `path` nulo = la raíz."""
    path_filter = WebCapture.path.is_(None) if path is None else WebCapture.path == path
    result = await db.execute(
        select(WebCapture)
        .where(WebCapture.asset_id == asset_id, WebCapture.host == host, path_filter)
        .order_by(WebCapture.captured_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def list_captures(
    db: AsyncSession, asset_id: uuid.UUID, *, host: str | None, limit: int, offset: int
) -> tuple[int, list[WebCapture]]:
    conditions = [WebCapture.asset_id == asset_id]
    if host:
        conditions.append(WebCapture.host == host)
    total = await db.scalar(select(func.count()).select_from(WebCapture).where(*conditions)) or 0
    result = await db.execute(
        select(WebCapture)
        .where(*conditions)
        .order_by(WebCapture.captured_at.desc(), WebCapture.id)
        .limit(limit)
        .offset(offset)
    )
    return total, list(result.scalars().all())


async def hosts_summary(db: AsyncSession, asset_id: uuid.UUID) -> list[dict[str, Any]]:
    """Última captura de la raíz de cada host del activo (herramienta «web»), con su número de
    capturas y su último cambio. No incluye las rutas descubiertas por «dirbuster» (`path`)."""
    root = WebCapture.path.is_(None)
    latest = (
        select(WebCapture)
        .where(WebCapture.asset_id == asset_id, root)
        .distinct(WebCapture.host)
        .order_by(WebCapture.host, WebCapture.captured_at.desc())
    )
    rows = list((await db.execute(latest)).scalars().all())
    stats = await db.execute(
        select(
            WebCapture.host,
            func.count(),
            func.max(WebCapture.captured_at).filter(WebCapture.changed.is_(True)),
        )
        .where(WebCapture.asset_id == asset_id, root)
        .group_by(WebCapture.host)
    )
    by_host = {host: (count, last_change) for host, count, last_change in stats.all()}
    return [
        {"latest": r, "captures": by_host[r.host][0], "last_change_at": by_host[r.host][1]}
        for r in rows
    ]


async def discovered_routes_by_host(
    db: AsyncSession, asset_id: uuid.UUID
) -> dict[str, list[WebCapture]]:
    """Rutas descubiertas por «dirbuster» (última captura por cada `(host, path)`), agrupadas por
    host y ordenadas por ruta. Alimenta la sublista «Rutas descubiertas» del listado de Webs."""
    latest = (
        select(WebCapture)
        .where(WebCapture.asset_id == asset_id, WebCapture.path.is_not(None))
        .distinct(WebCapture.host, WebCapture.path)
        .order_by(WebCapture.host, WebCapture.path, WebCapture.captured_at.desc())
    )
    by_host: dict[str, list[WebCapture]] = {}
    for row in (await db.execute(latest)).scalars().all():
        by_host.setdefault(row.host, []).append(row)
    return by_host


async def get_capture(db: AsyncSession, capture_id: uuid.UUID) -> WebCapture | None:
    return await db.get(WebCapture, capture_id)
