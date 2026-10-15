"""Dominios legítimos: lista compartida de plataformas y servicios conocidos (ver LegitDomain).

La usan las herramientas (el worker la pasa en `params["legit_domains"]` a las que declaran
`Tool.needs_legit_domains`) y la lectura de las capturas web: los dominios hermanos del certificado
TLS se filtran al consultarlos, así que los cambios en la lista valen también para las capturas
antiguas.
"""

from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.legit_domain import LegitDomain
from app.schemas.legit_domain import LegitDomainCreate
from app.services.exceptions import ConflictError
from app.tools.domains import in_domains


async def list_domains(db: AsyncSession) -> list[LegitDomain]:
    result = await db.execute(select(LegitDomain).order_by(LegitDomain.domain))
    return list(result.scalars().all())


async def domains(db: AsyncSession) -> list[str]:
    result = await db.execute(select(LegitDomain.domain).order_by(LegitDomain.domain))
    return list(result.scalars().all())


async def add(db: AsyncSession, data: LegitDomainCreate) -> LegitDomain:
    item = LegitDomain(domain=data.domain, note=data.note)
    db.add(item)
    try:
        await db.commit()
    except IntegrityError as e:
        await db.rollback()
        raise ConflictError(f"{data.domain} ya está en la lista") from e
    await db.refresh(item)
    return item


async def remove(db: AsyncSession, domain: str) -> bool:
    item = await db.get(LegitDomain, domain.lower())
    if item is None:
        return False
    await db.delete(item)
    await db.commit()
    return True


def filter_tls(
    tls: dict[str, Any] | None, host: str, legit: list[str]
) -> dict[str, Any] | None:
    """Certificado con los dominios hermanos legítimos aparte (`legit_sans`). Si el propio host es
    legítimo (drive.google.com), el certificado es de la plataforma: todos sus hermanos lo son."""
    if not tls or not tls.get("foreign_sans"):
        return tls
    sans: list[str] = tls["foreign_sans"]
    legit_host = in_domains(host, legit)
    hidden = sans if legit_host else [s for s in sans if in_domains(s, legit)]
    return {
        **tls,
        "foreign_sans": [s for s in sans if s not in hidden],
        "legit_sans": hidden,
        "legit_host": legit_host,
    }
