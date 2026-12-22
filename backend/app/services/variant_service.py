"""Dominios parecidos (typosquatting): dominios oficiales del cliente, variantes vigiladas y sus
comprobaciones.

La comprobación se lanza a mano desde la ficha del cliente (sin periódicas por cliente) y la hace el
worker (`workers/variant_runner.py`): genera las variantes de cada dominio oficial
(`tools/typosquat.generate`), consulta su DNS en los resolvers públicos y, de las registradas, el
RDAP. Guarda todas (también las no registradas) para saber qué cambia de una comprobación a otra.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.asset import Asset, AssetType
from app.models.client import Client
from app.models.user import User, actor_fields
from app.models.watched_variant import VariantScan, VariantScanStatus, WatchedVariant
from app.schemas.asset import normalize_domain, refang
from app.services.exceptions import ConflictError
from app.tools.typosquat import split_domain
from app.workers.celery_app import celery_app

MAX_OFFICIAL_DOMAINS = 20
# Una comprobación pendiente o en curso de hace más de esto se da por perdida (worker caído).
STALE_SCAN = timedelta(hours=3)
ACTIVE = (VariantScanStatus.PENDING.value, VariantScanStatus.RUNNING.value)


class OfficialDomainError(ValueError):
    pass


def clean_official_domains(raw: list[str]) -> list[str]:
    """Normaliza (admite defanged y `www.`), quita repetidos y valida que se puedan variar."""
    domains: list[str] = []
    for value in raw:
        value = refang(str(value).strip()).removeprefix("*.").removeprefix("www.")
        if not value:
            continue
        try:
            domain = normalize_domain(value)
        except ValueError as e:
            raise OfficialDomainError(f"{value}: {e}") from e
        name, suffix = split_domain(domain)
        if not name or not suffix:
            raise OfficialDomainError(f"{value}: no es un dominio registrable")
        registrable = f"{name}.{suffix}"
        if registrable not in domains:
            domains.append(registrable)
    if len(domains) > MAX_OFFICIAL_DOMAINS:
        raise OfficialDomainError(f"Como mucho {MAX_OFFICIAL_DOMAINS} dominios oficiales")
    return domains


async def set_official_domains(db: AsyncSession, client: Client, raw: list[str]) -> Client:
    client.official_domains = clean_official_domains(raw)
    await db.commit()
    await db.refresh(client)
    return client


async def latest_scan(db: AsyncSession, client_id: uuid.UUID) -> VariantScan | None:
    return await db.scalar(
        select(VariantScan)
        .where(VariantScan.client_id == client_id)
        .order_by(VariantScan.created_at.desc())
        .limit(1)
    )


async def start_scan(db: AsyncSession, client: Client, actor: User | None) -> VariantScan:
    """Crea la comprobación y la encola en el worker. Una sola a la vez por cliente."""
    if not client.official_domains:
        raise ConflictError("El cliente no tiene dominios oficiales: añádelos antes")
    now = datetime.now(UTC)
    active = (
        await db.scalars(
            select(VariantScan).where(
                VariantScan.client_id == client.id, VariantScan.status.in_(ACTIVE)
            )
        )
    ).all()
    for scan in active:
        if now - (scan.started_at or scan.created_at) < STALE_SCAN:
            raise ConflictError("Ya hay una comprobación en marcha para este cliente")
        scan.status = VariantScanStatus.FAILED.value
        scan.error = "Se dio por perdida (no terminó a tiempo)"
        scan.finished_at = now
    scan = VariantScan(client_id=client.id, **actor_fields(actor))
    db.add(scan)
    await db.commit()
    await db.refresh(scan)
    celery_app.send_task("variants.scan", args=[str(scan.id)])
    return scan


async def list_variants(
    db: AsyncSession,
    client_id: uuid.UUID,
    *,
    registered: bool | None = None,
    q: str | None = None,
    limit: int = 1000,
) -> tuple[int, list[tuple[WatchedVariant, uuid.UUID | None]]]:
    """Variantes del cliente (primero las registradas y las que han cambiado hace menos) con el
    activo de tipo dominio del mismo cliente que ya la registra, si existe."""
    query = select(WatchedVariant).where(WatchedVariant.client_id == client_id)
    if registered is not None:
        query = query.where(WatchedVariant.registered.is_(registered))
    if q:
        pattern = f"%{q.strip().lower()}%"
        query = query.where(
            or_(WatchedVariant.variant.ilike(pattern), WatchedVariant.unicode.ilike(pattern))
        )
    total = await db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = (
        await db.scalars(
            query.order_by(
                WatchedVariant.registered.desc(),
                WatchedVariant.changed_at.desc().nulls_last(),
                WatchedVariant.variant,
            ).limit(limit)
        )
    ).all()
    names = [r.variant for r in rows]
    assets = (
        dict(
            (
                await db.execute(
                    select(Asset.value, Asset.id).where(
                        Asset.type == AssetType.DOMAIN,
                        Asset.client_id == client_id,
                        Asset.value.in_(names),
                    )
                )
            ).all()
        )
        if names
        else {}
    )
    return total, [(r, assets.get(r.variant)) for r in rows]


async def counts(db: AsyncSession, client_id: uuid.UUID) -> dict[str, int]:
    row = (
        await db.execute(
            select(
                func.count(),
                func.count().filter(WatchedVariant.registered.is_(True)),
                func.count().filter(WatchedVariant.resolves.is_(True)),
                func.count().filter(WatchedVariant.has_mx.is_(True)),
            ).where(WatchedVariant.client_id == client_id)
        )
    ).one()
    return {"total": row[0], "registered": row[1], "resolves": row[2], "has_mx": row[3]}


def describe_change(old: WatchedVariant, new: dict[str, Any]) -> str | None:
    """Qué cambió respecto a la comprobación anterior, o None si nada relevante."""
    changes: list[str] = []
    if new["registered"] != old.registered:
        changes.append("Registrada" if new["registered"] else "Ya no está registrada")
    if new["resolves"] != old.resolves:
        changes.append("Empieza a resolver" if new["resolves"] else "Deja de resolver")
    elif new["resolves"] and set(new["ips"]) != set(old.ips or []):
        changes.append("Otras IPs")
    if new["has_mx"] != old.has_mx:
        changes.append("Con correo (MX)" if new["has_mx"] else "Sin correo (MX)")
    if new["registered"] and old.registered and set(new["ns"]) != set(old.ns or []):
        changes.append("Otros NS")
    return " · ".join(changes) or None


async def prune_removed(db: AsyncSession, client: Client) -> int:
    """Quita las variantes de dominios que ya no son oficiales."""
    result = await db.execute(
        delete(WatchedVariant).where(
            WatchedVariant.client_id == client.id,
            WatchedVariant.base_domain.not_in(client.official_domains or [""]),
        )
    )
    return result.rowcount or 0
