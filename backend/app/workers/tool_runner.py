"""Ejecución de herramientas en el worker. Cada tarea usa su propio engine con NullPool porque
las conexiones asyncpg no se comparten entre event loops (cada tarea hace su asyncio.run)."""

import asyncio
import base64
import json
import logging
import re
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.models.asset import Asset, AssetStatus
from app.models.asset_property_change import AssetPropertyChange
from app.models.asset_status_change import AssetStatusChange
from app.models.tool import ToolConfig, ToolRun, ToolRunStatus, ToolTrigger, ToolWordlist
from app.models.web_capture import WebCapture
from app.services import (
    audit_service,
    evidence_service,
    legit_domain_service,
    lifecycle_service,
    provider_service,
    settings_service,
    tool_key_service,
    tool_service,
    vps_service,
    web_capture_service,
)
from app.tools import TOOLS, AssetSnapshot, ToolError, ToolResult
from app.tools.domains import is_ip, target_host

logger = logging.getLogger(__name__)


@asynccontextmanager
async def _sessions() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    try:
        yield async_sessionmaker(engine, expire_on_commit=False)
    finally:
        await engine.dispose()


LIST_DIFF_SAMPLE = 20


def _item_key(item: Any) -> str:
    """Clave comparable de un elemento de lista (los diccionarios no son hashables)."""
    return json.dumps(item, sort_keys=True, default=str) if isinstance(item, dict) else str(item)


def _item_label(item: Any) -> str:
    """Texto del elemento en el log: `label` de los diccionarios si lo tienen."""
    if isinstance(item, dict):
        return str(item.get("label") or _item_key(item))
    return str(item)


def _same_items(old: list[Any] | None, new: list[Any]) -> bool:
    return {_item_key(i) for i in old or []} == {_item_key(i) for i in new}


def _list_change(old: list[Any] | None, new: list[Any]) -> tuple[str, str]:
    """Resumen legible del cambio de una propiedad lista (valor anterior, valor nuevo)."""
    before = {_item_key(i): i for i in old or []}
    after = {_item_key(i): i for i in new}
    added = sorted(_item_label(after[k]) for k in after.keys() - before.keys())
    removed = sorted(_item_label(before[k]) for k in before.keys() - after.keys())

    def sample(items: list[Any]) -> str:
        shown = ", ".join(map(str, items[:LIST_DIFF_SAMPLE]))
        rest = len(items) - LIST_DIFF_SAMPLE
        return shown + (f" y {rest} más" if rest > 0 else "")

    def count(n: int) -> str:
        return f"{n} elemento" if n == 1 else f"{n} elementos"

    parts = [count(len(new))]
    if added:
        parts.append(f"+{len(added)}: {sample(added)}")
    if removed:
        parts.append(f"−{len(removed)}: {sample(removed)}")
    return count(len(before)), " · ".join(parts)


def _to_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
    return str(value)


async def _fail(Session: async_sessionmaker[AsyncSession], run_id: uuid.UUID, error: str) -> None:
    """Cierra la ejecución como fallida (nunca queda «en curso» indefinidamente)."""
    async with Session() as db:
        run = await db.get(ToolRun, run_id)
        if run is not None and run.status in (ToolRunStatus.PENDING, ToolRunStatus.RUNNING):
            run.status = ToolRunStatus.FAILED
            run.error = error
            run.finished_at = datetime.now(UTC)
            await db.commit()


async def execute(run_id: uuid.UUID) -> None:
    async with _sessions() as Session:
        # 1. Marcar en curso y tomar una instantánea del activo.
        try:
            async with Session() as db:
                run = await db.get(ToolRun, run_id)
                if run is None or run.status != ToolRunStatus.PENDING:
                    return
                tool_key = run.tool_key
                asset = await db.get(Asset, run.asset_id)
                if asset is None:
                    await _fail(Session, run_id, "El activo ya no existe")
                    return
                tool = TOOLS.get(tool_key)
                run.status = ToolRunStatus.RUNNING
                run.started_at = datetime.now(UTC)
                await db.commit()
                snapshot = AssetSnapshot(
                    id=asset.id,
                    type=asset.type,
                    value=asset.value,
                    status=asset.status,
                    whois_created_at=asset.whois_created_at,
                    registrar=asset.registrar,
                    subdomain_count=asset.subdomain_count,
                    subdomains=asset.subdomains,
                    dns_records=asset.dns_records,
                    platform=asset.platform,
                )
                config = await db.get(ToolConfig, tool_key)
                tool_settings = (
                    tool.resolve_settings(config.settings if config else None) if tool else {}
                )
                # Parámetros de la ejecución (p. ej. los hosts elegidos) y, si la herramienta lo
                # pide, el diccionario editable (tool_wordlists).
                tool_params: dict[str, Any] = dict(run.params or {})
                if tool is not None and tool.needs_wordlist:
                    wordlist = await db.get(ToolWordlist, tool_key)
                    tool_params["paths"] = wordlist.content.splitlines() if wordlist else []
                if tool is not None and tool.needs_legit_domains:
                    tool_params["legit_domains"] = await legit_domain_service.domains(db)
                if tool is not None and tool.needs_user_agents:
                    # Todos los user agents o solo el principal: lo elegido al lanzarla a mano o,
                    # si no, la configuración de la herramienta (automáticas y periódicas).
                    tool_params["user_agents"] = select_user_agents(
                        tool_params.pop("ua_rotation", None),
                        config,
                        await settings_service.user_agents(db),
                    )
                if tool is not None and tool.needs_platform_catalog:
                    providers = await provider_service.list_providers(db, active_only=True)
                    tool_params["platform_catalog"] = [
                        {"name": p.name, "host_suffixes": p.match_rules.get("host_suffixes", [])}
                        for p in providers
                        if (p.match_rules or {}).get("host_suffixes")
                    ]
                if tool is not None and tool.api_keys:
                    tool_params["api_keys"] = tool_key_service.resolve(tool, config)
                if tool is not None and tool.needs_last_capture:
                    tool_params["capture"] = await _last_capture(db, asset)
                use_vps = bool(tool and tool.supports_vps and config and config.use_vps)
                # Salida por la IP del servidor desactivada en la configuración general: lo que
                # toque al objetivo sin VPS no se ejecuta (también lo que ya estaba en cola).
                direct_blocked = bool(
                    tool
                    and tool.supports_vps
                    and not use_vps
                    and not await settings_service.direct_egress_allowed(db)
                )
        except Exception as e:
            logger.exception("Error preparando la ejecución %s", run_id)
            await _fail(Session, run_id, f"Error preparando la ejecución: {e}")
            return

        # 2. Salida por el VPS (fail-closed): si el túnel no está sano, no se ejecuta.
        result: ToolResult | None = None
        error: str | None = None
        tool_params["egress"] = {}
        if direct_blocked and tool is not None:
            error = tool_service.DIRECT_EGRESS_BLOCKED.format(tool=f"«{tool.name}»")
        elif use_vps:
            try:
                async with Session() as db:
                    tool_params["egress"] = await vps_service.ensure_tunnel(db)
            except vps_service.VpsUnavailableError as e:
                error = str(e)
            except Exception as e:
                logger.exception("Error levantando el túnel al VPS (run %s)", run_id)
                error = f"Error levantando el túnel al VPS: {e}"

        # 3. Ejecutar la herramienta fuera de la sesión (puede tardar y sale a la red).
        if error is None:
            if tool is None:
                error = f"La herramienta «{tool_key}» ya no existe en el catálogo"
            else:
                try:
                    result = await asyncio.to_thread(tool.run, snapshot, tool_settings, tool_params)
                except ToolError as e:
                    error = str(e)
                except Exception as e:
                    logger.exception("Fallo inesperado en %s (run %s)", tool_key, run_id)
                    error = f"Error inesperado: {e}"

        # Si el túnel cayó a mitad, lo que vio la herramienta («no responde») es fallo nuestro y
        # no del objetivo: se descarta para no marcar webs caídas ni sugerir «Retirado».
        if result is not None and use_vps:
            if await vps_service.tunnel_healthy():
                result.output["vps"] = tool_params["egress"].get("name")
            else:
                result = None
                error = (
                    "El túnel al VPS cayó durante la ejecución: los resultados no son fiables y se "
                    "han descartado"
                )

        # 4. Aplicar cambios al activo, registrarlos en el log y cerrar la ejecución. Si algo falla
        # al guardar, la ejecución queda como fallida (nunca «en curso» indefinidamente).
        new_status = None
        try:
            async with Session() as db:
                run = await db.get(ToolRun, run_id)
                asset = await db.get(Asset, snapshot.id)
                if run is None:
                    return
                if result is not None and tool is not None and asset is not None:
                    for field, new in result.changes.items():
                        if field not in tool.writes:
                            logger.warning(
                                "%s intentó modificar %s (no declarado)", tool.key, field
                            )
                            continue
                        old = getattr(asset, field)
                        if old == new:
                            continue
                        setattr(asset, field, new)
                        if field in tool.unlogged:
                            continue
                        if isinstance(new, dict):
                            # Diccionario de listas (p. ej. registros DNS): un diff por clave,
                            # registrado como «campo.clave».
                            for key in sorted(set(old or {}) | set(new)):
                                before = (old or {}).get(key, [])
                                after = new.get(key, [])
                                if _same_items(before, after):
                                    continue
                                old_text, new_text = _list_change(before, after)
                                db.add(
                                    AssetPropertyChange(
                                        asset_id=asset.id,
                                        field=f"{field}.{key}",
                                        old_value=old_text,
                                        new_value=new_text,
                                        tool_key=tool.key,
                                        tool_run_id=run.id,
                                    )
                                )
                            continue
                        if isinstance(new, list):
                            if _same_items(old, new):
                                # Mismo contenido (p. ej. sin valor → vacío): no se registra.
                                continue
                            old_text, new_text = _list_change(old, new)
                        else:
                            old_text, new_text = _to_text(old), _to_text(new)
                        db.add(
                            AssetPropertyChange(
                                asset_id=asset.id,
                                field=field,
                                old_value=old_text,
                                new_value=new_text,
                                tool_key=tool.key,
                                tool_run_id=run.id,
                            )
                        )
                    if result.captures:
                        await _store_captures(db, asset, run, result.captures)
                    stored = [
                        await evidence_service.store_tool_file(db, asset.id, tool.key, run.id, f)
                        for f in result.files
                    ]
                    if stored:
                        result.output["evidence"] = " · ".join(stored)
                    new_status = await _apply_status_change(db, asset, result, snapshot.status)
                    run.output = result.output
                    run.status = ToolRunStatus.SUCCESS
                    if new_status is None and tool.key == lifecycle_service.OBSERVER:
                        # Una comprobación nueva: reglas del ciclo de vida (la propia ejecución
                        # ya cuenta como observación).
                        await db.flush()
                        new_status = await lifecycle_service.evaluate(db, asset)
                else:
                    run.status = ToolRunStatus.FAILED
                    run.error = error or "El activo ya no existe"
                run.finished_at = datetime.now(UTC)
                await db.commit()
        except Exception as e:
            logger.exception("Error guardando el resultado de %s (run %s)", tool_key, run_id)
            await _fail(Session, run_id, f"Error al guardar el resultado: {e}")
            return

        # 5. Mismos disparadores que un cambio de estado manual. Un fallo aquí no cambia el
        # resultado de esta ejecución, que ya está guardada.
        if new_status is not None:
            try:
                async with Session() as db:
                    asset = await db.get(Asset, snapshot.id)
                    if asset is not None:
                        await tool_service.dispatch(
                            db, asset, ToolTrigger.ON_STATUS_CHANGE, new_status
                        )
            except Exception:
                logger.exception("Error lanzando los disparadores tras el run %s", run_id)


async def _apply_status_change(
    db: AsyncSession, asset: Asset, result: ToolResult, seen_status: AssetStatus
):
    """Aplica el cambio de estado que pide la herramienta y lo anota en el historial. Solo si el
    activo sigue en el estado con el que la herramienta lo decidió (`seen_status`): si el analista
    lo cambió mientras se ejecutaba, manda su cambio."""
    if result.status_change is None:
        return None
    to_status, note = result.status_change
    if asset.status == to_status or asset.status != seen_status:
        return None
    lifecycle_service.clear_suggestion(asset)
    change = AssetStatusChange(
        asset_id=asset.id, from_status=asset.status, to_status=to_status, note=note[:500]
    )
    db.add(change)
    await db.flush()
    await db.refresh(change, ["changed_at"])
    asset.apply_status(to_status, change.changed_at)
    return to_status


_SAFE_HOST = re.compile(r"^[a-z0-9][a-z0-9.-]{0,252}$")


def _safe_capture_host(host: str) -> bool:
    """Host válido para guardar una captura (también es carpeta en disco): un nombre DNS o una IP
    literal (el host de una URL puede ser una IPv6, con «:»). Nunca contiene «/»."""
    return bool(_SAFE_HOST.match(host)) or is_ip(host)


def _web_state(capture: WebCapture | None) -> str | None:
    if capture is None:
        return None
    if not capture.reachable:
        return "Sin respuesta"
    return f"{capture.status_code} · {capture.final_url}"


async def _last_capture(db: AsyncSession, asset: Asset) -> dict[str, Any] | None:
    """Última captura de la propia URL (la raíz de su host, sin ruta), para las herramientas que
    trabajan sobre ella sin red (`Tool.needs_last_capture`)."""
    host = target_host(asset.type, asset.value)
    if not host:
        return None
    capture = await web_capture_service.latest_for(db, asset.id, host, None)
    if capture is None:
        return None
    return {
        "requested_url": capture.requested_url,
        "final_url": capture.final_url,
        "status_code": capture.status_code,
        "reachable": capture.reachable,
        "redirect_chain": capture.redirect_chain or [],
        "captured_at": _to_text(capture.captured_at),
    }


def select_user_agents(
    requested: object, config: ToolConfig | None, agents: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """User agents de una ejecución: todos (rotación) o solo el principal. Manda lo elegido al
    lanzarla a mano (`params["ua_rotation"]`); si no, la configuración de la herramienta (las
    automáticas y las periódicas). Sin configuración, rotación."""
    rotation = requested if isinstance(requested, bool) else (config.ua_rotation if config else True)
    return agents if rotation else agents[:1]


def _save_screenshot(root: Path, stem: Path, b64: str | None, variant: int = 0) -> str | None:
    """Guarda la captura PNG (la principal o la de la variante `variant`) y da su ruta relativa."""
    if not b64:
        return None
    relative = stem.with_name(f"{stem.name}-ua{variant}.png" if variant else f"{stem.name}.png")
    (root / relative).parent.mkdir(parents=True, exist_ok=True)
    (root / relative).write_bytes(base64.b64decode(b64))
    return str(relative)


def _visit_error(visit: dict[str, Any]) -> str | None:
    """Motivo de no tener web: el general y el de cada intento (https, http)."""
    if visit.get("reachable"):
        return None
    attempts = [a["error"] for a in visit.get("attempts") or [] if a.get("error")]
    return " · ".join(filter(None, [visit.get("error"), *attempts])) or None


def _variant_row(visit: dict[str, Any], screenshot: str | None) -> dict[str, Any]:
    """Visita con otro user agent que vio un contenido distinto, tal como se guarda en
    `web_captures.ua_variants` (sin la imagen, que va al disco)."""
    return {
        "label": visit.get("label"),
        "user_agent": visit.get("user_agent"),
        "mobile": bool(visit.get("mobile")),
        "reachable": bool(visit.get("reachable")),
        "requested_url": visit.get("requested_url"),
        "final_url": visit.get("final_url"),
        "status_code": visit.get("status"),
        "title": visit.get("title"),
        "redirect_chain": visit.get("redirect_chain") or [],
        "visual_hash": visit.get("visual_hash"),
        "screenshot_path": screenshot,
        "error": _visit_error(visit),
        "analysis": visit.get("analysis"),
        "differences": visit.get("differences") or [],
    }


async def _store_captures(
    db: AsyncSession, asset: Asset, run: ToolRun, captures: list[dict[str, Any]]
) -> None:
    """Guarda cada visita web (captura en disco + fila en web_captures), la compara con la
    anterior del mismo host y, si ha cambiado, lo anota en el registro de cambios del activo."""
    root = Path(settings.captures_dir)
    for cap in captures:
        host = str(cap.get("host", "")).lower()
        if not _safe_capture_host(host):
            logger.warning("Captura descartada: host no válido %r", host)
            continue
        # `path` no nulo = ruta descubierta por «dirbuster» (se anida bajo su host en el listado
        # de Webs). Nulo = captura de la raíz del host (herramienta «web»).
        route = cap.get("path")
        previous = await web_capture_service.latest_for(db, asset.id, host, route)
        changed, summary = web_capture_service.compare(previous, cap)
        now = datetime.now(UTC)
        stem = Path(str(asset.id)) / host / f"{now:%Y%m%dT%H%M%S%fZ}"
        screenshot = _save_screenshot(root, stem, cap.get("screenshot_b64"))
        variants = [
            _variant_row(v, _save_screenshot(root, stem, v.get("screenshot_b64"), i + 1))
            for i, v in enumerate(cap.get("ua_variants") or [])
        ]
        db.add(
            WebCapture(
                asset_id=asset.id,
                tool_run_id=run.id,
                host=host,
                path=route,
                captured_at=now,
                reachable=bool(cap.get("reachable")),
                requested_url=cap.get("requested_url"),
                final_url=cap.get("final_url"),
                status_code=cap.get("status"),
                title=cap.get("title"),
                redirect_chain=cap.get("redirect_chain") or [],
                text_hash=cap.get("text_hash"),
                visual_hash=cap.get("visual_hash"),
                content_length=cap.get("content_length"),
                content_type=cap.get("content_type"),
                screenshot_path=screenshot,
                error=_visit_error(cap),
                changed=changed,
                change_summary=summary,
                analysis=cap.get("analysis"),
                tls=cap.get("tls"),
                user_agent=cap.get("label"),
                user_agents_checked=cap.get("user_agents_checked") or [],
                ua_variants=variants,
            )
        )
        # El registro de cambios del activo solo recoge las webs raíz (no las rutas descubiertas,
        # que llenarían el log). Las rutas se ven en el listado de Webs.
        if changed and route is None:
            db.add(
                AssetPropertyChange(
                    asset_id=asset.id,
                    field=f"web.{host}",
                    old_value=_web_state(previous),
                    new_value=summary,
                    tool_key=run.tool_key,
                    tool_run_id=run.id,
                )
            )


async def schedule_due() -> int:
    async with _sessions() as Session, Session() as db:
        return await tool_service.schedule_due(db)


async def reap_orphaned(active_run_ids: set[uuid.UUID] | None, checked_at: datetime) -> int:
    async with _sessions() as Session, Session() as db:
        return await tool_service.reap_orphaned_runs(db, active_run_ids, checked_at)


async def lifecycle_evaluate_due() -> int:
    """Reglas del ciclo de vida con tiempo en el estado; lanza los disparadores de los activos que
    cambian de estado, como un cambio manual."""
    async with _sessions() as Session, Session() as db:
        changed = await lifecycle_service.evaluate_due(db)
        for asset_id in changed:
            try:
                asset = await db.get(Asset, asset_id)
                if asset is not None:
                    await tool_service.dispatch(
                        db, asset, ToolTrigger.ON_STATUS_CHANGE, asset.status
                    )
            except Exception:
                logger.exception("Error lanzando los disparadores del activo %s", asset_id)
        return len(changed)


async def lifecycle_refresh() -> int:
    async with _sessions() as Session, Session() as db:
        return await lifecycle_service.refresh_suggestions(db)


async def purge_access_log() -> int:
    """Borra del registro de acceso lo que tenga más días que los de la configuración general."""
    async with _sessions() as Session, Session() as db:
        days = (await settings_service.get(db)).access_log_days
        return await audit_service.purge_access(db, days)
