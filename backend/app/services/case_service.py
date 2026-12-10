"""Casos de takedown: un caso por activo, con sus solicitudes a cada vía y la cronología de cada una
(models/takedown_case.py). El envío es manual: el analista marca la solicitud como enviada.

Nada de aquí cambia el estado del activo: el caso solo **sugiere** «Solicitado» cuando ya se ha
enviado alguna solicitud (`status_suggestion`), y el analista lo confirma."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.core.scope import FULL, ClientScope
from app.models.asset import Asset, AssetStatus
from app.models.evidence import Evidence
from app.models.provider import Provider
from app.models.takedown_case import (
    SUBMITTED_STATUSES,
    CaseStatus,
    RequestEventKind,
    RequestStatus,
    TakedownCase,
    TakedownRequest,
    TakedownRequestEvent,
)
from app.models.user import User, actor_fields
from app.schemas.takedown_case import (
    CaseAssetRef,
    RequestEventCreate,
    TakedownCaseCreate,
    TakedownCaseListItem,
    TakedownCaseRead,
    TakedownCaseUpdate,
    TakedownRequestCreate,
    TakedownRequestUpdate,
)
from app.services.exceptions import ConflictError


class CaseNotFoundError(Exception):
    pass


class InvalidReferenceError(ValueError):
    """Proveedor o evidencia que no existe o no es del activo. Se traduce a 422."""


# Estados del activo desde los que una solicitud enviada sugiere pasar a «Solicitado».
_SUGGEST_REQUESTED_FROM = frozenset(
    {AssetStatus.DETECTED, AssetStatus.CONFIRMED, AssetStatus.REACTIVATED, AssetStatus.REJECTED}
)


def _now() -> datetime:
    return datetime.now(UTC)


# --- Lectura -------------------------------------------------------------------------------


async def get_case(db: AsyncSession, asset_id: uuid.UUID) -> TakedownCase | None:
    result = await db.execute(
        select(TakedownCase)
        .options(selectinload(TakedownCase.requests).selectinload(TakedownRequest.events))
        .where(TakedownCase.asset_id == asset_id)
        .execution_options(populate_existing=True)
    )
    return result.scalar_one_or_none()


def status_suggestion(case: TakedownCase, asset: Asset) -> AssetStatus | None:
    """«Solicitado» si se ha enviado alguna solicitud desde el último cambio de estado del activo
    y el activo está en un estado previo a la solicitud (detectado, confirmado, reactivado o
    rechazado). Así, tras una reactivación, las solicitudes antiguas no cuentan."""
    if case.status != CaseStatus.OPEN.value or asset.status not in _SUGGEST_REQUESTED_FROM:
        return None
    since = asset.status_changed_at
    for r in case.requests:
        if r.status in SUBMITTED_STATUSES and r.sent_at and (since is None or r.sent_at >= since):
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
    request_status: RequestStatus | None = None,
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
    if client_id is not None:
        stmt = stmt.where(Asset.client_id == client_id)
    if request_status is not None or provider_id is not None:
        sub = select(TakedownRequest.case_id)
        if request_status is not None:
            sub = sub.where(TakedownRequest.status == request_status.value)
        if provider_id is not None:
            sub = sub.where(TakedownRequest.provider_id == provider_id)
        stmt = stmt.where(TakedownCase.id.in_(sub))
    if q and q.strip():
        term = q.strip()
        by_provider = select(TakedownRequest.case_id).where(
            TakedownRequest.provider_name.icontains(term, autoescape=True)
            | TakedownRequest.reference.icontains(term, autoescape=True)
        )
        stmt = stmt.where(
            Asset.value.icontains(term, autoescape=True) | TakedownCase.id.in_(by_provider)
        )
    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    # Los abiertos primero y, dentro, los de actividad más reciente.
    last_activity = (
        select(func.max(TakedownRequest.last_activity_at))
        .where(TakedownRequest.case_id == TakedownCase.id)
        .correlate(TakedownCase)
        .scalar_subquery()
    )
    stmt = (
        stmt.options(
            selectinload(TakedownCase.requests),
            joinedload(TakedownCase.asset).joinedload(Asset.client),
        )
        .order_by(
            (TakedownCase.status == CaseStatus.OPEN.value).desc(),
            func.coalesce(last_activity, TakedownCase.opened_at).desc(),
        )
        .limit(limit)
        .offset(offset)
    )
    cases = (await db.execute(stmt)).scalars().unique().all()
    return total, [_list_item(c) for c in cases]


def _list_item(case: TakedownCase) -> TakedownCaseListItem:
    by_status: dict[RequestStatus, int] = {}
    providers: list[str] = []
    for r in case.requests:
        by_status[RequestStatus(r.status)] = by_status.get(RequestStatus(r.status), 0) + 1
        name = r.provider_name or r.channel_value
        if name not in providers:
            providers.append(name)
    activity = [r.last_activity_at for r in case.requests]
    return TakedownCaseListItem(
        id=case.id,
        status=CaseStatus(case.status),
        opened_at=case.opened_at,
        closed_at=case.closed_at,
        asset=CaseAssetRef.model_validate(case.asset),
        requests_total=len(case.requests),
        requests_by_status=by_status,
        providers=providers,
        last_activity_at=max(activity) if activity else None,
    )


# --- Caso ----------------------------------------------------------------------------------


async def open_case(
    db: AsyncSession, asset: Asset, data: TakedownCaseCreate, actor: User | None = None
) -> TakedownCase:
    existing = await get_case(db, asset.id)
    if existing is not None:
        if existing.status == CaseStatus.CLOSED.value:
            raise ConflictError("El activo ya tiene un caso, cerrado: reábrelo")
        raise ConflictError("El activo ya tiene un caso abierto")
    case = TakedownCase(asset_id=asset.id, notes=data.notes, **actor_fields(actor))
    db.add(case)
    await db.commit()
    return await get_case(db, asset.id)  # type: ignore[return-value]


async def update_case(
    db: AsyncSession, case: TakedownCase, data: TakedownCaseUpdate
) -> TakedownCase:
    fields = data.model_fields_set
    if "notes" in fields:
        case.notes = data.notes
    if "close_reason" in fields:
        case.close_reason = data.close_reason
    if data.status is not None and data.status.value != case.status:
        case.status = data.status.value
        if data.status == CaseStatus.CLOSED:
            case.closed_at = _now()
        else:
            # Reabierto: el motivo del cierre anterior ya no aplica.
            case.closed_at = None
            if "close_reason" not in fields:
                case.close_reason = None
    await db.commit()
    return await get_case(db, case.asset_id)  # type: ignore[return-value]


# --- Solicitudes ---------------------------------------------------------------------------


async def _check_references(
    db: AsyncSession,
    asset: Asset,
    provider_id: uuid.UUID | None,
    evidence_ids: list[uuid.UUID] | None,
) -> None:
    if provider_id is not None and await db.get(Provider, provider_id) is None:
        raise InvalidReferenceError("El proveedor no existe")
    if evidence_ids:
        found = set(
            await db.scalars(
                select(Evidence.id).where(
                    Evidence.asset_id == asset.id, Evidence.id.in_(evidence_ids)
                )
            )
        )
        if found != set(evidence_ids):
            raise InvalidReferenceError("Alguna evidencia no existe o no es de este activo")


def _event(
    request: TakedownRequest,
    kind: RequestEventKind,
    actor: User | None,
    *,
    from_status: str | None = None,
    to_status: str | None = None,
    note: str | None = None,
    occurred_at: datetime | None = None,
) -> None:
    extra: dict[str, Any] = {"occurred_at": occurred_at} if occurred_at else {}
    request.events.append(
        TakedownRequestEvent(
            kind=kind.value,
            from_status=from_status,
            to_status=to_status,
            note=note,
            **extra,
            **actor_fields(actor),
        )
    )


async def create_request(
    db: AsyncSession, asset: Asset, data: TakedownRequestCreate, actor: User | None = None
) -> TakedownCase:
    """Crea la solicitud y, si el activo aún no tiene caso, lo abre. En un caso cerrado no se
    crean solicitudes: hay que reabrirlo."""
    await _check_references(db, asset, data.provider_id, data.evidence_ids)
    case = await get_case(db, asset.id)
    if case is None:
        case = TakedownCase(asset_id=asset.id, requests=[], **actor_fields(actor))
        db.add(case)
    elif case.status == CaseStatus.CLOSED.value:
        raise ConflictError("El caso está cerrado: reábrelo para añadir solicitudes")
    now = _now()
    sent = data.status == RequestStatus.SENT
    request = TakedownRequest(
        provider_id=data.provider_id,
        route_kind=data.route_kind,
        provider_name=data.provider_name,
        route_reason=data.route_reason,
        channel_kind=data.channel_kind,
        channel_value=data.channel_value,
        subject=data.subject,
        body=data.body,
        evidence_ids=[str(e) for e in data.evidence_ids],
        reference=data.reference,
        status=data.status.value,
        sent_at=(data.sent_at or now) if sent else None,
        last_activity_at=now,
        events=[],
        **actor_fields(actor),
    )
    case.requests.append(request)
    _event(request, RequestEventKind.CREATED, actor, to_status=data.status.value)
    await db.commit()
    return await get_case(db, asset.id)  # type: ignore[return-value]


def _find_request(case: TakedownCase, request_id: uuid.UUID) -> TakedownRequest:
    request = next((r for r in case.requests if r.id == request_id), None)
    if request is None:
        raise CaseNotFoundError("La solicitud no existe")
    return request


async def update_request(
    db: AsyncSession,
    asset: Asset,
    case: TakedownCase,
    request_id: uuid.UUID,
    data: TakedownRequestUpdate,
    actor: User | None = None,
) -> TakedownCase:
    request = _find_request(case, request_id)
    fields = data.model_fields_set
    await _check_references(
        db, asset, None, data.evidence_ids if "evidence_ids" in fields else None
    )
    for name in ("channel_kind", "channel_value"):
        if name in fields and getattr(data, name) is not None:
            setattr(request, name, getattr(data, name))
    for name in ("subject", "body", "reference"):
        if name in fields:
            setattr(request, name, getattr(data, name))
    if "evidence_ids" in fields and data.evidence_ids is not None:
        request.evidence_ids = [str(e) for e in data.evidence_ids]
    now = _now()
    if data.status is not None and data.status.value != request.status:
        old = request.status
        request.status = data.status.value
        if data.status == RequestStatus.DRAFT:
            request.sent_at = None
        elif request.sent_at is None:
            request.sent_at = data.sent_at or now
        _event(
            request,
            RequestEventKind.STATUS,
            actor,
            from_status=old,
            to_status=request.status,
            note=data.note,
        )
    elif data.note:
        _event(request, RequestEventKind.NOTE, actor, note=data.note)
    if "sent_at" in fields and data.sent_at and request.status != RequestStatus.DRAFT.value:
        request.sent_at = data.sent_at
    request.last_activity_at = now
    await db.commit()
    return await get_case(db, asset.id)  # type: ignore[return-value]


async def add_event(
    db: AsyncSession,
    asset: Asset,
    case: TakedownCase,
    request_id: uuid.UUID,
    data: RequestEventCreate,
    actor: User | None = None,
) -> TakedownCase:
    request = _find_request(case, request_id)
    _event(
        request,
        RequestEventKind(data.kind),
        actor,
        note=data.note,
        occurred_at=data.occurred_at,
    )
    request.last_activity_at = _now()
    await db.commit()
    return await get_case(db, asset.id)  # type: ignore[return-value]


async def delete_request(
    db: AsyncSession, asset: Asset, case: TakedownCase, request_id: uuid.UUID
) -> TakedownCase:
    """Solo los borradores: lo enviado forma parte del historial del caso."""
    request = _find_request(case, request_id)
    if request.status != RequestStatus.DRAFT.value:
        raise ConflictError("Solo se pueden borrar los borradores; lo enviado queda en el caso")
    case.requests.remove(request)
    await db.delete(request)
    await db.commit()
    return await get_case(db, asset.id)  # type: ignore[return-value]
