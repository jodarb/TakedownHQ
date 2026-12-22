"""Capturas web: comparación entre visitas para detectar cambios, y consultas.

Una web «cambia» respecto a la captura anterior del mismo host si:
- cambia su disponibilidad (deja de responder o vuelve a responder), o
- cambia la URL final (otra redirección) o el código HTTP, o
- cambia el título, o
- el aspecto cambia de forma apreciable (distancia del hash perceptual ≥ VISUAL_THRESHOLD), o
- cambia el texto visible y además el aspecto cambia algo (≥ VISUAL_SUPPORT), o
- cambian los user agents que ven un contenido distinto del principal (`ua_variants`; solo si las
  dos capturas se hicieron rotando el user agent).
Un hash exacto del HTML daría falsos positivos en cada visita (tokens, fechas, anuncios).
"""

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.web_capture import WebCapture
from app.tools.user_agents import VISUAL_SUPPORT, VISUAL_THRESHOLD
from app.tools.user_agents import hamming as _hamming
from app.tools.user_agents import norm_url as _norm_url


def _variant_reasons(prev: WebCapture, cur: dict[str, Any]) -> list[str]:
    """Cambios en los user agents que ven un contenido distinto del principal. Solo si las dos
    capturas rotaron el user agent y solo con los que se probaron en las dos (si no, la primera
    captura con rotación, o una con solo el principal, sería un «cambio»)."""
    before_checked = prev.user_agents_checked or []
    after_checked = cur.get("user_agents_checked") or []
    if len(before_checked) < 2 or len(after_checked) < 2:
        return []
    common = set(before_checked) & set(after_checked)
    before = {v.get("label") for v in prev.ua_variants or []} & common
    after = {v.get("label") for v in cur.get("ua_variants") or []} & common
    reasons = []
    if after - before:
        reasons.append(f"Contenido distinto con: {', '.join(sorted(after - before))}")
    if before - after:
        reasons.append(f"Ya no hay contenido distinto con: {', '.join(sorted(before - after))}")
    return reasons


def compare(prev: WebCapture | None, cur: dict[str, Any]) -> tuple[bool, str | None]:
    """(¿cambió?, resumen) de la visita `cur` respecto a la captura anterior del mismo host."""
    if prev is None:
        return False, None
    reachable = bool(cur.get("reachable"))
    if prev.reachable != reachable:
        return True, "Vuelve a responder" if reachable else "Deja de responder"
    if not reachable:
        variants = _variant_reasons(prev, cur)
        return (True, "Cambió: " + "; ".join(variants)) if variants else (False, None)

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
    reasons.extend(_variant_reasons(prev, cur))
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
