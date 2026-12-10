"""Lectura de los registros de auditoría (`audit_log`, por registro) y de acceso (`access_log`),
con sus filtros, la exportación del de acceso en formato de Apache y su limpieza por antigüedad."""

import json
import tempfile
import uuid
import zipfile
from collections.abc import AsyncIterator, Iterable
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AccessLogEntry, AuditCategory, AuditEvent


async def list_events(
    db: AsyncSession,
    *,
    category: AuditCategory | None = None,
    user_id: uuid.UUID | None = None,
    action: str | None = None,
    ip: str | None = None,
    q: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    failed: bool | None = None,
    limit: int = 200,
    offset: int = 0,
) -> tuple[int, list[AuditEvent]]:
    """Entradas de auditoría, de la más reciente a la más antigua, y su total. `q` busca en el
    usuario y la ruta; `ip`, por prefijo; `failed` filtra por respuestas de error (≥ 400) o
    correctas."""
    conditions = []
    if category is not None:
        conditions.append(AuditEvent.category == category.value)
    if user_id is not None:
        conditions.append(AuditEvent.user_id == user_id)
    if action:
        conditions.append(AuditEvent.action == action)
    if ip:
        conditions.append(AuditEvent.ip.startswith(ip, autoescape=True))
    if q:
        conditions.append(
            or_(
                AuditEvent.username.icontains(q, autoescape=True),
                AuditEvent.path.icontains(q, autoescape=True),
            )
        )
    if since is not None:
        conditions.append(AuditEvent.at >= since)
    if until is not None:
        conditions.append(AuditEvent.at < until)
    if failed is not None:
        conditions.append(AuditEvent.status_code >= 400 if failed else AuditEvent.status_code < 400)
    total = await db.scalar(select(func.count()).select_from(AuditEvent).where(*conditions)) or 0
    result = await db.execute(
        select(AuditEvent)
        .where(*conditions)
        .order_by(AuditEvent.at.desc(), AuditEvent.id)
        .limit(limit)
        .offset(offset)
    )
    return total, list(result.scalars().all())


async def actions(db: AsyncSession, category: AuditCategory) -> list[str]:
    """Acciones que aparecen en un registro (para el filtro de la UI)."""
    result = await db.execute(
        select(AuditEvent.action)
        .distinct()
        .where(AuditEvent.category == category.value)
        .order_by(AuditEvent.action)
    )
    return list(result.scalars().all())


# Clases de código de respuesta: «2xx» → [200, 300).
STATUS_CLASSES = {"1xx": 100, "2xx": 200, "3xx": 300, "4xx": 400, "5xx": 500}


def _access_conditions(
    *,
    user_id: uuid.UUID | None,
    anonymous: bool | None,
    ip: str | None,
    method: str | None,
    status: str | None,
    q: str | None,
    since: datetime | None,
    until: datetime | None,
) -> list:
    conditions = []
    if user_id is not None:
        conditions.append(AccessLogEntry.user_id == user_id)
    if anonymous is not None:
        conditions.append(
            AccessLogEntry.username.is_(None) if anonymous else AccessLogEntry.username.is_not(None)
        )
    if ip:
        conditions.append(AccessLogEntry.ip.startswith(ip, autoescape=True))
    if method:
        conditions.append(AccessLogEntry.method == method.upper())
    if status:
        if status in STATUS_CLASSES:
            low = STATUS_CLASSES[status]
            conditions.append(AccessLogEntry.status_code.between(low, low + 99))
        elif status.isdigit():
            conditions.append(AccessLogEntry.status_code == int(status))
    if q:
        conditions.append(
            or_(
                AccessLogEntry.path.icontains(q, autoescape=True),
                AccessLogEntry.user_agent.icontains(q, autoescape=True),
            )
        )
    if since is not None:
        conditions.append(AccessLogEntry.at >= since)
    if until is not None:
        conditions.append(AccessLogEntry.at < until)
    return conditions


async def list_access(
    db: AsyncSession,
    *,
    user_id: uuid.UUID | None = None,
    anonymous: bool | None = None,
    ip: str | None = None,
    method: str | None = None,
    status: str | None = None,
    q: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = 200,
    offset: int = 0,
) -> tuple[int, list[AccessLogEntry]]:
    """Registro de acceso, de lo más reciente a lo más antiguo, y su total. `status` es un código
    («404») o una clase («4xx»); `q` busca en la ruta y el user-agent; `anonymous`, las peticiones
    sin sesión o con ella."""
    conditions = _access_conditions(
        user_id=user_id,
        anonymous=anonymous,
        ip=ip,
        method=method,
        status=status,
        q=q,
        since=since,
        until=until,
    )
    total = (
        await db.scalar(select(func.count()).select_from(AccessLogEntry).where(*conditions)) or 0
    )
    result = await db.execute(
        select(AccessLogEntry)
        .where(*conditions)
        .order_by(AccessLogEntry.at.desc(), AccessLogEntry.id)
        .limit(limit)
        .offset(offset)
    )
    return total, list(result.scalars().all())


def _quote(value: str | None) -> str:
    if not value:
        return '"-"'
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def apache_line(e: AccessLogEntry) -> str:
    """Una entrada en formato *combined* de Apache, con la duración (ms) al final:
    `ip - usuario [10/Dec/2026:10:15:00 +0000] "GET /ruta HTTP/1.1" 200 1234 "referer" "ua" 12`."""
    at = e.at.astimezone(UTC).strftime("%d/%b/%Y:%H:%M:%S +0000")
    request = f"{e.method} {e.path} HTTP/{e.http_version}"
    size = str(e.size) if e.size is not None else "-"
    return (
        f"{e.ip or '-'} - {e.username or '-'} [{at}] {_quote(request)} {e.status_code} {size} "
        f"{_quote(e.referer)} {_quote(e.user_agent)} {e.duration_ms}"
    )


EXPORT_MAX = 100_000


async def export_access(db: AsyncSession, **filters) -> Iterable[str]:
    """Las entradas filtradas (como mucho EXPORT_MAX, las más recientes), en orden cronológico y
    en formato de Apache."""
    _, rows = await list_access(db, limit=EXPORT_MAX, offset=0, **filters)
    return (apache_line(e) + "\n" for e in reversed(rows))


# Descarga de los registros completos o de un rango de tiempo (sin los demás filtros ni límite de
# líneas): leídos por lotes en orden cronológico, para no cargar millones de filas en memoria.
DOWNLOAD_LOGS = ("activity", "admin", "users", "access")
_BATCH = 2000


def log_filename(log: str) -> str:
    """Nombre del fichero de un registro dentro de la descarga: el de acceso en formato de Apache
    (`.log`) y el resto en JSON Lines (`.jsonl`, una entrada por línea)."""
    return "access.log" if log == "access" else f"audit-{log}.jsonl"


def event_line(e: AuditEvent) -> str:
    """Una entrada de auditoría como una línea JSON."""
    return json.dumps(
        {
            "at": e.at.astimezone(UTC).isoformat().replace("+00:00", "Z"),
            "category": e.category,
            "action": e.action,
            "username": e.username,
            "user_id": str(e.user_id) if e.user_id else None,
            "ip": e.ip,
            "method": e.method,
            "path": e.path,
            "status": e.status_code,
            "detail": e.detail,
        },
        ensure_ascii=False,
    )


async def iter_log(
    db: AsyncSession, log: str, since: datetime | None, until: datetime | None
) -> AsyncIterator[str]:
    """Las líneas de un registro (`DOWNLOAD_LOGS`) entre `since` (incluido) y `until` (excluido),
    de la más antigua a la más reciente, cada una con su salto de línea."""
    model = AccessLogEntry if log == "access" else AuditEvent
    conditions = [] if log == "access" else [AuditEvent.category == log]
    if since is not None:
        conditions.append(model.at >= since)
    if until is not None:
        conditions.append(model.at < until)
    last: tuple[datetime, uuid.UUID] | None = None
    while True:
        query = select(model).where(*conditions)
        if last is not None:
            query = query.where(tuple_(model.at, model.id) > tuple_(*last))
        rows = list(
            (await db.execute(query.order_by(model.at, model.id).limit(_BATCH))).scalars().all()
        )
        for e in rows:
            yield (apache_line(e) if log == "access" else event_line(e)) + "\n"
        if len(rows) < _BATCH:
            return
        last = (rows[-1].at, rows[-1].id)


async def zip_logs(
    db: AsyncSession, since: datetime | None, until: datetime | None
) -> AsyncIterator[bytes]:
    """Los cuatro registros en un ZIP. Se escribe primero en un temporal (en memoria hasta 32 MB,
    después en disco) y luego se envía por trozos."""
    with tempfile.SpooledTemporaryFile(max_size=32 * 1024 * 1024) as tmp:
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for log in DOWNLOAD_LOGS:
                with archive.open(log_filename(log), "w", force_zip64=True) as member:
                    async for line in iter_log(db, log, since, until):
                        member.write(line.encode())
        tmp.seek(0)
        while chunk := tmp.read(1024 * 1024):
            yield chunk


async def purge_access(db: AsyncSession, days: int, now: datetime | None = None) -> int:
    """Borra las entradas de acceso con más de `days` días."""
    cutoff = (now or datetime.now(UTC)) - timedelta(days=days)
    result = await db.execute(delete(AccessLogEntry).where(AccessLogEntry.at < cutoff))
    await db.commit()
    return result.rowcount or 0
