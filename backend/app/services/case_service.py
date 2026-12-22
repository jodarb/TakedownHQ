"""Casos de takedown: cada caso es una petición de retirada a una vía, con su cronología y sus
evidencias (models/takedown_case.py). Un activo tiene varios, abiertos a la vez si se pide a varias
vías en paralelo. Un solo estado: pendiente de enviar, enviado (los dos, abiertos), resuelto con
éxito o resuelto sin éxito (cerrados). El envío es manual: el analista registra el caso como
enviado.

Nada de aquí cambia el estado del activo: el caso solo **sugiere** «Solicitado» cuando ya se ha
enviado (`status_suggestion`), y el analista lo confirma."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.core.scope import FULL, ClientScope
from app.models.asset import Asset, AssetStatus
from app.models.evidence import Evidence
from app.models.provider import Provider
from app.models.takedown_case import (
    OPEN_STATUSES,
    CaseEventKind,
    CaseStatus,
    TakedownCase,
    TakedownCaseEvent,
)
from app.models.user import User, actor_fields
from app.schemas.takedown_case import (
    CaseEventCreate,
    TakedownCaseCreate,
    TakedownCaseListItem,
    TakedownCaseRead,
    TakedownCaseUpdate,
)
from app.services.exceptions import ConflictError


class CaseNotFoundError(Exception):
    pass


class InvalidReferenceError(ValueError):
    """Proveedor o evidencia que no existe o no es del activo. Se traduce a 422."""


# Estados del activo desde los que un caso enviado sugiere pasar a «Solicitado».
_SUGGEST_REQUESTED_FROM = frozenset(
    {AssetStatus.DETECTED, AssetStatus.CONFIRMED, AssetStatus.REACTIVATED, AssetStatus.REJECTED}
)


def _now() -> datetime:
    return datetime.now(UTC)


# --- Lectura -------------------------------------------------------------------------------


def _is_open():
    return TakedownCase.status.in_([s.value for s in OPEN_STATUSES])


def _full_case():
    return (
        select(TakedownCase)
        .options(selectinload(TakedownCase.events))
        .execution_options(populate_existing=True)
    )


async def list_asset_cases(db: AsyncSession, asset_id: uuid.UUID) -> list[TakedownCase]:
    """Los casos del activo: los abiertos primero y, dentro, del más reciente al más antiguo."""
    result = await db.execute(
        _full_case()
        .where(TakedownCase.asset_id == asset_id)
        .order_by(
            _is_open().desc(), TakedownCase.number.desc()
        )
    )
    return list(result.scalars().all())


async def get_case(db: AsyncSession, asset_id: uuid.UUID, case_id: uuid.UUID) -> TakedownCase:
    """Un caso del activo; `CaseNotFoundError` si no existe o es de otro activo."""
    result = await db.execute(
        _full_case().where(TakedownCase.asset_id == asset_id, TakedownCase.id == case_id)
    )
    case = result.scalar_one_or_none()
    if case is None:
        raise CaseNotFoundError("El caso no existe")
    return case


def status_suggestion(case: TakedownCase, asset: Asset) -> AssetStatus | None:
    """«Solicitado» si el caso está enviado (y sin resolver), se envió después del último cambio de
    estado del activo y el activo está en un estado previo a la solicitud (detectado, confirmado,
    reactivado o rechazado). Así, tras una reactivación, los envíos antiguos no cuentan."""
    if case.status != CaseStatus.SENT.value or asset.status not in _SUGGEST_REQUESTED_FROM:
        return None
    since = asset.status_changed_at
    if case.sent_at and (since is None or case.sent_at >= since):
        return AssetStatus.REQUESTED
    return None


def to_read(case: TakedownCase, asset: Asset) -> TakedownCaseRead:
    read = TakedownCaseRead.model_validate(case)
    read.status_suggestion = status_suggestion(case, asset)
    return read


async def list_cases(
    db: AsyncSession,
    scope: ClientScope = FULL,
    status: CaseStatus | None = None,
    open_only: bool | None = None,
    client_id: uuid.UUID | None = None,
    provider_id: uuid.UUID | None = None,
    q: str | None = None,
    limit: int = 200,
    offset: int = 0,
) -> tuple[int, list[TakedownCaseListItem]]:
    stmt = select(TakedownCase).join(Asset, Asset.id == TakedownCase.asset_id)
    stmt = scope.where(stmt)
    if status is not None:
        stmt = stmt.where(TakedownCase.status == status.value)
    if open_only is not None:
        stmt = stmt.where(_is_open() if open_only else ~_is_open())
    if client_id is not None:
        stmt = stmt.where(Asset.client_id == client_id)
    if provider_id is not None:
        stmt = stmt.where(TakedownCase.provider_id == provider_id)
    if q and q.strip():
        term = q.strip()
        stmt = stmt.where(
            Asset.value.icontains(term, autoescape=True)
            | TakedownCase.provider_name.icontains(term, autoescape=True)
            | TakedownCase.reference.icontains(term, autoescape=True)
        )
    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    # Los abiertos primero y, dentro, los de actividad más reciente.
    stmt = (
        stmt.options(joinedload(TakedownCase.asset).joinedload(Asset.client))
        .order_by(
            _is_open().desc(),
            TakedownCase.last_activity_at.desc(),
        )
        .limit(limit)
        .offset(offset)
    )
    cases = (await db.execute(stmt)).scalars().unique().all()
    return total, [TakedownCaseListItem.model_validate(c) for c in cases]


# --- Escritura -----------------------------------------------------------------------------


async def _check_provider(db: AsyncSession, provider_id: uuid.UUID | None) -> None:
    if provider_id is not None and await db.get(Provider, provider_id) is None:
        raise InvalidReferenceError("El proveedor no existe")


async def _claim_evidence(
    db: AsyncSession, asset: Asset, case_id: uuid.UUID, evidence_ids: list[uuid.UUID]
) -> None:
    """Pasa al caso evidencias del activo. Valen las del activo sin caso y las que ya son de este
    caso; las de otro activo o de otro caso, no."""
    if not evidence_ids:
        return
    ids = set(evidence_ids)
    found = set(
        await db.scalars(
            select(Evidence.id).where(
                Evidence.asset_id == asset.id,
                Evidence.id.in_(ids),
                (Evidence.case_id.is_(None)) | (Evidence.case_id == case_id),
            )
        )
    )
    if found != ids:
        raise InvalidReferenceError(
            "Alguna evidencia no existe, no es de este activo o ya es de otro caso"
        )
    await db.execute(update(Evidence).where(Evidence.id.in_(ids)).values(case_id=case_id))


def _event(
    case: TakedownCase,
    kind: CaseEventKind,
    actor: User | None,
    *,
    from_status: str | None = None,
    to_status: str | None = None,
    note: str | None = None,
    occurred_at: datetime | None = None,
) -> None:
    extra: dict[str, Any] = {"occurred_at": occurred_at} if occurred_at else {}
    case.events.append(
        TakedownCaseEvent(
            kind=kind.value,
            from_status=from_status,
            to_status=to_status,
            note=note,
            **extra,
            **actor_fields(actor),
        )
    )


async def open_case(
    db: AsyncSession, asset: Asset, data: TakedownCaseCreate, actor: User | None = None
) -> TakedownCase:
    """Abre un caso (la petición a una vía) con el número siguiente del activo. Dos altas a la vez
    en el mismo activo chocarían con la restricción única `(asset_id, number)`: la segunda
    falla."""
    await _check_provider(db, data.provider_id)
    last = await db.scalar(
        select(func.max(TakedownCase.number)).where(TakedownCase.asset_id == asset.id)
    )
    now = _now()
    sent = data.status == CaseStatus.SENT
    case = TakedownCase(
        asset_id=asset.id,
        number=(last or 0) + 1,
        notes=data.notes,
        provider_id=data.provider_id,
        route_kind=data.route_kind,
        provider_name=data.provider_name,
        route_reason=data.route_reason,
        channel_kind=data.channel_kind,
        channel_value=data.channel_value,
        subject=data.subject,
        body=data.body,
        reference=data.reference,
        status=data.status.value,
        sent_at=(data.sent_at or now) if sent else None,
        last_activity_at=now,
        events=[],
        **actor_fields(actor),
    )
    db.add(case)
    if asset.requested_at is None:
        # «Solicitado» del activo: la hora del primer caso, si no se puso a mano.
        asset.requested_at = now
    _event(case, CaseEventKind.CREATED, actor, to_status=data.status.value)
    await db.flush()
    claimed = list(data.evidence_ids)
    if data.email_evidence_id is not None:
        claimed.append(data.email_evidence_id)
        case.email_evidence_id = data.email_evidence_id
    await _claim_evidence(db, asset, case.id, claimed)
    await db.commit()
    return await get_case(db, asset.id, case.id)


async def update_case(
    db: AsyncSession,
    asset: Asset,
    case: TakedownCase,
    data: TakedownCaseUpdate,
    actor: User | None = None,
) -> TakedownCase:
    fields = data.model_fields_set
    for name in ("notes", "subject", "body", "reference"):
        if name in fields:
            setattr(case, name, getattr(data, name))
    for name in ("channel_kind", "channel_value"):
        if name in fields and getattr(data, name) is not None:
            setattr(case, name, getattr(data, name))
    if "email_evidence_id" in fields:
        if data.email_evidence_id is not None:
            await _claim_evidence(db, asset, case.id, [data.email_evidence_id])
        case.email_evidence_id = data.email_evidence_id

    # Estado, con su evento.
    now = _now()
    if data.status is not None and data.status.value != case.status:
        old = case.status
        case.status = data.status.value
        if data.status == CaseStatus.PENDING:
            case.sent_at = None
        elif case.sent_at is None:
            case.sent_at = data.sent_at or now
        # Resuelto: cerrado desde ahora; de vuelta a abierto, ya no.
        case.closed_at = None if data.status in OPEN_STATUSES else (case.closed_at or now)
        _event(
            case,
            CaseEventKind.STATUS,
            actor,
            from_status=old,
            to_status=case.status,
            note=data.note,
        )
    elif data.note:
        _event(case, CaseEventKind.NOTE, actor, note=data.note)
    if "sent_at" in fields and data.sent_at and case.status != CaseStatus.PENDING.value:
        case.sent_at = data.sent_at
    case.last_activity_at = now
    await db.commit()
    return await get_case(db, asset.id, case.id)


async def attach_evidence(
    db: AsyncSession, asset: Asset, case: TakedownCase, evidence_ids: list[uuid.UUID]
) -> TakedownCase:
    await _claim_evidence(db, asset, case.id, evidence_ids)
    case.last_activity_at = _now()
    await db.commit()
    return await get_case(db, asset.id, case.id)


async def check_upload_case(db: AsyncSession, asset_id: uuid.UUID, case_id: uuid.UUID) -> None:
    """Para subir una evidencia directamente a un caso: el caso tiene que ser del activo."""
    await get_case(db, asset_id, case_id)


async def add_event(
    db: AsyncSession,
    asset: Asset,
    case: TakedownCase,
    data: CaseEventCreate,
    actor: User | None = None,
) -> TakedownCase:
    _event(case, CaseEventKind(data.kind), actor, note=data.note, occurred_at=data.occurred_at)
    case.last_activity_at = _now()
    await db.commit()
    return await get_case(db, asset.id, case.id)


async def delete_case(db: AsyncSession, case: TakedownCase) -> None:
    """Solo los pendientes de enviar: lo enviado forma parte del historial. Sus evidencias vuelven
    al activo."""
    if case.status != CaseStatus.PENDING.value:
        raise ConflictError("Solo se pueden borrar los casos pendientes de enviar")
    await db.delete(case)
    await db.commit()
