"""Comprobación de los dominios parecidos de un cliente, en el worker (tarea `variants.scan`).

Genera las variantes de cada dominio oficial, consulta su DNS en los resolvers públicos (en
paralelo, con un tope) y, de las que están registradas y aún no tienen fecha de creación, el RDAP
(con un tope por comprobación, para no saturar los servidores RDAP). Guarda todas las variantes y
anota qué cambió respecto a la comprobación anterior.
"""

import asyncio
import logging
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any

import dns.exception
from sqlalchemy import select

from app.models.client import Client
from app.models.watched_variant import VariantScan, VariantScanStatus, WatchedVariant
from app.services import variant_service
from app.tools import rdap, typosquat
from app.workers.tool_runner import _sessions

logger = logging.getLogger(__name__)

# Variantes por dominio oficial y consultas DNS en paralelo.
MAX_VARIANTS_PER_DOMAIN = 3000
DNS_WORKERS = 24
# Consultas RDAP por comprobación (solo de registradas sin fecha de creación).
MAX_RDAP = 40


def _check_all(domains: list[str]) -> dict[str, dict[str, Any] | None]:
    """DNS de cada dominio; None si no se pudo saber (timeout, SERVFAIL)."""
    res = typosquat.resolver()

    def one(domain: str) -> tuple[str, dict[str, Any] | None]:
        try:
            return domain, typosquat.check_dns(res, domain)
        except dns.exception.DNSException:
            return domain, None

    with ThreadPoolExecutor(max_workers=DNS_WORKERS) as pool:
        return dict(pool.map(one, domains))


def _rdap_all(domains: list[str]) -> dict[str, dict[str, Any]]:
    with rdap.client() as client:
        return {d: typosquat.check_rdap(client, d) for d in domains}


async def execute(scan_id: uuid.UUID) -> None:
    async with _sessions() as Session:
        try:
            await _execute(Session, scan_id)
        except Exception as e:
            logger.exception("Fallo en la comprobación de variantes %s", scan_id)
            async with Session() as db:
                scan = await db.get(VariantScan, scan_id)
                if scan is not None and scan.status in variant_service.ACTIVE:
                    scan.status = VariantScanStatus.FAILED.value
                    scan.error = f"Error inesperado: {e}"
                    scan.finished_at = datetime.now(UTC)
                    await db.commit()


async def _execute(Session, scan_id: uuid.UUID) -> None:
    async with Session() as db:
        scan = await db.get(VariantScan, scan_id)
        if scan is None or scan.status != VariantScanStatus.PENDING.value:
            return
        client = await db.get(Client, scan.client_id)
        if client is None:
            return
        scan.status = VariantScanStatus.RUNNING.value
        scan.started_at = datetime.now(UTC)
        official = list(client.official_domains or [])
        await variant_service.prune_removed(db, client)
        await db.commit()

    generated: dict[str, typosquat.Variant] = {}
    bases: dict[str, str] = {}
    for base in official:
        for v in typosquat.generate(base, MAX_VARIANTS_PER_DOMAIN):
            # Un dominio oficial nunca es variante de otro.
            if v.domain not in generated and v.domain not in official:
                generated[v.domain] = v
                bases[v.domain] = base

    results = await asyncio.to_thread(_check_all, list(generated))
    now = datetime.now(UTC)
    summary = {
        "generated": len(generated),
        "checked": 0,
        "failed": 0,
        "registered": 0,
        "new_registered": 0,
        "changed": 0,
    }

    async with Session() as db:
        client_id = scan.client_id
        existing = {
            v.variant: v
            for v in (
                await db.scalars(
                    select(WatchedVariant).where(WatchedVariant.client_id == client_id)
                )
            ).all()
        }
        # Dominios oficiales que ya se habían comprobado: en los nuevos, lo que se encuentra es lo
        # que había, no un cambio.
        seen_bases = {v.base_domain for v in existing.values()}
        need_rdap: list[str] = []
        for domain, variant in generated.items():
            data = results.get(domain)
            row = existing.get(domain)
            if data is None:
                summary["failed"] += 1
                if row is None:
                    db.add(
                        WatchedVariant(
                            client_id=client_id,
                            base_domain=bases[domain],
                            variant=domain,
                            fuzzer=variant.fuzzer,
                            unicode=variant.unicode,
                            registered=False,
                            resolves=False,
                            has_mx=False,
                            ips=[],
                            ns=[],
                            mx=[],
                        )
                    )
                continue
            summary["checked"] += 1
            if data["registered"]:
                summary["registered"] += 1
            if row is None:
                row = WatchedVariant(
                    client_id=client_id,
                    base_domain=bases[domain],
                    variant=domain,
                    fuzzer=variant.fuzzer,
                    unicode=variant.unicode,
                    first_seen_at=now,
                )
                db.add(row)
                if data["registered"]:
                    row.registered_at = now
                    # En la primera comprobación de un dominio oficial no es un cambio.
                    if bases[domain] in seen_bases:
                        row.changed_at = now
                        row.change_summary = "Registrada"
            else:
                change = variant_service.describe_change(row, data) if row.last_checked_at else None
                if change:
                    row.changed_at = now
                    row.change_summary = change
                    summary["changed"] += 1
                if data["registered"] and not row.registered:
                    row.registered_at = now
                    summary["new_registered"] += 1
                row.base_domain = bases[domain]
                row.fuzzer = variant.fuzzer
            row.registered = data["registered"]
            row.resolves = data["resolves"]
            row.has_mx = data["has_mx"]
            row.ips = data["ips"]
            row.ns = data["ns"]
            row.mx = data["mx"]
            row.last_checked_at = now
            if data["registered"] and row.whois_created_at is None:
                need_rdap.append(domain)
        # La primera comprobación de un dominio oficial no cuenta lo registrado como «nuevo».
        summary["new_registered"] += sum(
            1
            for d in generated
            if d not in existing
            and bases[d] in seen_bases
            and (results.get(d) or {}).get("registered")
        )
        await db.commit()

    if need_rdap:
        rdap_data = await asyncio.to_thread(_rdap_all, need_rdap[:MAX_RDAP])
        async with Session() as db:
            rows = (
                await db.scalars(
                    select(WatchedVariant).where(
                        WatchedVariant.client_id == client_id,
                        WatchedVariant.variant.in_(list(rdap_data)),
                    )
                )
            ).all()
            for row in rows:
                info = rdap_data.get(row.variant) or {}
                if info.get("whois_created_at"):
                    row.whois_created_at = info["whois_created_at"]
                if info.get("registrar"):
                    row.registrar = info["registrar"]
            await db.commit()

    async with Session() as db:
        scan = await db.get(VariantScan, scan_id)
        if scan is not None:
            scan.status = VariantScanStatus.SUCCESS.value
            scan.summary = summary
            scan.finished_at = datetime.now(UTC)
            await db.commit()
