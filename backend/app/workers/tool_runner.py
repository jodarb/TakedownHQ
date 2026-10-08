"""Ejecución de herramientas en el worker. Cada tarea usa su propio engine con NullPool porque
las conexiones asyncpg no se comparten entre event loops (cada tarea hace su asyncio.run)."""

import asyncio
import json
import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.models.asset import Asset
from app.models.asset_property_change import AssetPropertyChange
from app.models.tool import ToolRun, ToolRunStatus
from app.services import tool_service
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
                dns_records=asset.dns_records,
            )

        # 2. Ejecutar la herramienta fuera de la sesión (puede tardar y sale a la red).
        result: ToolResult | None = None
        error: str | None = None
        if tool is None:
            error = f"La herramienta «{run.tool_key}» ya no existe en el catálogo"
        else:
            try:
                result = await asyncio.to_thread(tool.run, snapshot)
            except ToolError as e:
                error = str(e)
            except Exception as e:
                logger.exception("Fallo inesperado en %s (run %s)", run.tool_key, run_id)
                error = f"Error inesperado: {e}"

        # 3. Aplicar cambios al activo, registrarlos en el log y cerrar la ejecución.
        async with Session() as db:
            run = await db.get(ToolRun, run_id)
            asset = await db.get(Asset, snapshot.id)
            if run is None:
                return
            if result is not None and tool is not None and asset is not None:
                for field, new in result.changes.items():
                    if field not in tool.writes:
                        logger.warning("%s intentó modificar %s (no declarado)", tool.key, field)
                        continue
                    old = getattr(asset, field)
                    if old == new:
                        continue
                    setattr(asset, field, new)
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
                run.output = result.output
                run.status = ToolRunStatus.SUCCESS
            else:
                run.status = ToolRunStatus.FAILED
                run.error = error or "El activo ya no existe"
            run.finished_at = datetime.now(UTC)
            await db.commit()


async def schedule_due() -> int:
    async with _sessions() as Session, Session() as db:
        return await tool_service.schedule_due(db)
