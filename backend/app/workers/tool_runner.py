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
from app.models.asset import Asset
from app.models.asset_property_change import AssetPropertyChange
from app.models.asset_status_change import AssetStatusChange
from app.models.tool import ToolConfig, ToolRun, ToolRunStatus, ToolTrigger
from app.models.web_capture import WebCapture
from app.services import tool_service, web_capture_service
from app.tools import TOOLS, AssetSnapshot, ToolError, ToolResult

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


async def execute(run_id: uuid.UUID) -> None:
    async with _sessions() as Session:
        # 1. Marcar en curso y tomar una instantánea del activo.
        async with Session() as db:
            run = await db.get(ToolRun, run_id)
            if run is None or run.status != ToolRunStatus.PENDING:
                return
            asset = await db.get(Asset, run.asset_id)
            tool = TOOLS.get(run.tool_key)
            if asset is None:
                return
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
            )
            config = await db.get(ToolConfig, run.tool_key)
            tool_settings = (
                tool.resolve_settings(config.settings if config else None) if tool else {}
            )

        # 2. Ejecutar la herramienta fuera de la sesión (puede tardar y sale a la red).
        result: ToolResult | None = None
        error: str | None = None
        if tool is None:
            error = f"La herramienta «{run.tool_key}» ya no existe en el catálogo"
        else:
            try:
                result = await asyncio.to_thread(tool.run, snapshot, tool_settings)
            except ToolError as e:
                error = str(e)
            except Exception as e:
                logger.exception("Fallo inesperado en %s (run %s)", run.tool_key, run_id)
                error = f"Error inesperado: {e}"

        # 3. Aplicar cambios al activo, registrarlos en el log y cerrar la ejecución. Si algo falla
        # al guardar, la ejecución queda como fallida (nunca «en curso» indefinidamente).
        try:
            async with Session() as db:
                run = await db.get(ToolRun, run_id)
                asset = await db.get(Asset, snapshot.id)
                if run is None:
                    return
                new_status = None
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
                    new_status = await _apply_status_change(db, asset, result)
                    run.output = result.output
                    run.status = ToolRunStatus.SUCCESS
                else:
                    run.status = ToolRunStatus.FAILED
                    run.error = error or "El activo ya no existe"
                run.finished_at = datetime.now(UTC)
                await db.commit()
                if new_status is not None and asset is not None:
                    # Mismos disparadores que un cambio de estado manual.
                    await tool_service.dispatch(db, asset, ToolTrigger.ON_STATUS_CHANGE, new_status)
        except Exception as e:
            logger.exception("Error guardando el resultado de %s (run %s)", run.tool_key, run_id)
            async with Session() as db:
                failed = await db.get(ToolRun, run_id)
                if failed is not None:
                    failed.status = ToolRunStatus.FAILED
                    failed.error = f"Error al guardar el resultado: {e}"
                    failed.finished_at = datetime.now(UTC)
                    await db.commit()


async def _apply_status_change(db: AsyncSession, asset: Asset, result: ToolResult):
    """Aplica el cambio de estado que pide la herramienta y lo anota en el historial."""
    if result.status_change is None:
        return None
    to_status, note = result.status_change
    if asset.status == to_status:
        return None
    change = AssetStatusChange(
        asset_id=asset.id, from_status=asset.status, to_status=to_status, note=note[:500]
    )
    db.add(change)
    await db.flush()
    await db.refresh(change, ["changed_at"])
    asset.status = to_status
    asset.status_changed_at = change.changed_at
    return to_status


_SAFE_HOST = re.compile(r"^[a-z0-9][a-z0-9.-]{0,252}$")


def _web_state(capture: WebCapture | None) -> str | None:
    if capture is None:
        return None
    if not capture.reachable:
        return "Sin respuesta"
    return f"{capture.status_code} · {capture.final_url}"


async def _store_captures(
    db: AsyncSession, asset: Asset, run: ToolRun, captures: list[dict[str, Any]]
) -> None:
    """Guarda cada visita web (captura en disco + fila en web_captures), la compara con la
    anterior del mismo host y, si ha cambiado, lo anota en el registro de cambios del activo."""
    root = Path(settings.captures_dir)
    for cap in captures:
        host = str(cap.get("host", "")).lower()
        if not _SAFE_HOST.match(host):
            logger.warning("Captura descartada: host no válido %r", host)
            continue
        previous = await web_capture_service.latest_for_host(db, asset.id, host)
        changed, summary = web_capture_service.compare(previous, cap)
        now = datetime.now(UTC)
        path: str | None = None
        if cap.get("screenshot_b64"):
            relative = Path(str(asset.id)) / host / f"{now:%Y%m%dT%H%M%S%fZ}.png"
            (root / relative).parent.mkdir(parents=True, exist_ok=True)
            (root / relative).write_bytes(base64.b64decode(cap["screenshot_b64"]))
            path = str(relative)
        # Motivo de no tener web: el general y el de cada intento (https, http).
        attempts = [a["error"] for a in cap.get("attempts") or [] if a.get("error")]
        error = None
        if not cap.get("reachable"):
            error = " · ".join(filter(None, [cap.get("error"), *attempts])) or None
        db.add(
            WebCapture(
                asset_id=asset.id,
                tool_run_id=run.id,
                host=host,
                captured_at=now,
                reachable=bool(cap.get("reachable")),
                requested_url=cap.get("requested_url"),
                final_url=cap.get("final_url"),
                status_code=cap.get("status"),
                title=cap.get("title"),
                redirect_chain=cap.get("redirect_chain") or [],
                text_hash=cap.get("text_hash"),
                visual_hash=cap.get("visual_hash"),
                screenshot_path=path,
                error=error,
                changed=changed,
                change_summary=summary,
                analysis=cap.get("analysis"),
            )
        )
        if changed:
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
