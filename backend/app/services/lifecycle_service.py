"""Reglas del ciclo de vida (Configuración → Ciclo de vida): deciden qué cambios de estado se
sugieren o se aplican solos. Las crea el administrador; no hay ninguna fija en el código.

- **Observaciones:** cada ejecución correcta de «¿Sigue en línea?» (`liveness`), con sus señales
  (`tools/liveness.signals`). Para la racha de N seguidas solo cuentan las que **empezaron después
  del último cambio de estado**: así una comprobación que estaba en curso cuando el analista cambió
  el estado no decide nada (no se pisa su cambio) y una regla no salta con datos de antes.
- **Evaluación** (`match`): las reglas activas del estado actual, por `position`; manda la primera
  que se cumple. «Aplicar» cambia el estado con la nota «Automático (regla «…»): motivo» y lanza los
  disparadores del nuevo estado, como un cambio manual (sin permiso para salir por la IP del
  servidor). «Sugerir» deja la sugerencia en el activo (`Asset.status_suggestion*`), que se borra
  al cambiar de estado o cuando ya no se cumple ninguna regla.
- **Cuándo:** tras cada comprobación de «¿Sigue en línea?» (runner), en la pasada del planificador
  para las reglas con tiempo en el estado (`lifecycle.evaluate_due`, cada 15 min) y, al guardar
  reglas, se recalculan las sugerencias (`lifecycle.refresh`; nunca aplica: los cambios automáticos
  esperan a la siguiente comprobación o pasada).
"""

import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.asset import Asset, AssetStatus
from app.models.asset_status_change import AssetStatusChange
from app.models.lifecycle_rule import LifecycleRule, RuleAction, RuleMatch
from app.models.tool import ToolRun, ToolRunStatus
from app.schemas.lifecycle import LifecycleRuleWrite
from app.services.exceptions import ConflictError
from app.tools.liveness import SIGNALS, signals

logger = logging.getLogger(__name__)

OBSERVER = "liveness"
STATUS_NOTE_MAX = 500
STATUS_LABELS = {
    AssetStatus.DETECTED: "Detectado",
    AssetStatus.CONFIRMED: "Confirmado",
    AssetStatus.REQUESTED: "Solicitado",
    AssetStatus.TAKEN_DOWN: "Retirado",
    AssetStatus.REJECTED: "Rechazado",
    AssetStatus.REACTIVATED: "Reactivado",
    AssetStatus.DISCARDED: "Descartado",
}
_SIGNALS = {s.key: s for s in SIGNALS}


# --- CRUD --------------------------------------------------------------------------------------


async def list_rules(db: AsyncSession, enabled_only: bool = False) -> list[LifecycleRule]:
    stmt = select(LifecycleRule).order_by(LifecycleRule.position, LifecycleRule.created_at)
    if enabled_only:
        stmt = stmt.where(LifecycleRule.enabled.is_(True))
    return list((await db.execute(stmt)).scalars().all())


def _fill(rule: LifecycleRule, data: LifecycleRuleWrite) -> None:
    rule.name = data.name
    rule.enabled = data.enabled
    rule.from_statuses = [s.value for s in data.from_statuses]
    rule.to_status = data.to_status
    rule.action = data.action.value
    rule.match = data.match.value
    rule.conditions = [c.model_dump() for c in data.conditions]
    rule.previous = [c.model_dump() for c in data.previous]
    rule.consecutive = data.consecutive
    rule.min_days_in_status = data.min_days_in_status


async def create_rule(db: AsyncSession, data: LifecycleRuleWrite) -> LifecycleRule:
    rules = await list_rules(db)
    rule = LifecycleRule(position=(rules[-1].position + 1) if rules else 0)
    _fill(rule, data)
    db.add(rule)
    await db.commit()
    await db.refresh(rule)
    return rule


async def update_rule(
    db: AsyncSession, rule_id: uuid.UUID, data: LifecycleRuleWrite
) -> LifecycleRule | None:
    rule = await db.get(LifecycleRule, rule_id)
    if rule is None:
        return None
    _fill(rule, data)
    await db.commit()
    await db.refresh(rule)
    return rule


async def delete_rule(db: AsyncSession, rule_id: uuid.UUID) -> bool:
    rule = await db.get(LifecycleRule, rule_id)
    if rule is None:
        return False
    await db.delete(rule)
    # Sus sugerencias dejan de valer (las demás reglas se recalculan en `refresh_suggestions`).
    await db.execute(
        update(Asset).where(Asset.status_suggestion_rule_id == rule_id).values(**_NO_SUGGESTION)
    )
    await db.commit()
    return True


async def reorder(db: AsyncSession, ids: Sequence[uuid.UUID]) -> list[LifecycleRule]:
    rules = await list_rules(db)
    if sorted(map(str, ids)) != sorted(str(r.id) for r in rules):
        raise ConflictError("El orden debe incluir todas las reglas, una vez cada una")
    by_id = {r.id: r for r in rules}
    for position, rule_id in enumerate(ids):
        by_id[rule_id].position = position
    await db.commit()
    return await list_rules(db)


# --- Evaluación (sin BD) -----------------------------------------------------------------------


@dataclass(frozen=True)
class Observation:
    started_at: datetime
    signals: dict[str, str | None]
    reason: str | None = None


@dataclass(frozen=True)
class Match:
    rule: LifecycleRule
    reason: str


def _holds(condition: dict[str, Any], obs: Observation) -> bool:
    value = obs.signals.get(condition.get("signal", ""))
    return value is not None and value in condition.get("values", [])


def _all_hold(conditions: list[dict[str, Any]], match: str, obs: Observation) -> bool:
    results = (_holds(c, obs) for c in conditions)
    return any(results) if match == RuleMatch.ANY.value else all(results)


def _describe(conditions: list[dict[str, Any]], joiner: str) -> str:
    parts = []
    for c in conditions:
        signal = _SIGNALS.get(c.get("signal", ""))
        if signal is None:
            continue
        labels = dict(signal.values)
        values = " o ".join(labels.get(v, v) for v in c.get("values", []))
        parts.append(f"{signal.label}: {values}")
    return joiner.join(parts)


def match(
    rules: Sequence[LifecycleRule],
    status: AssetStatus,
    status_changed_at: datetime,
    observations: Sequence[Observation],
    now: datetime,
) -> Match | None:
    """Primera regla activa que se cumple. `observations`, de la más reciente a la más antigua."""
    since = [o for o in observations if o.started_at >= status_changed_at]
    for rule in rules:
        if not rule.enabled or status.value not in (rule.from_statuses or []):
            continue
        reasons: list[str] = []
        if rule.conditions:
            n = max(rule.consecutive or 1, 1)
            streak = since[:n]
            if len(streak) < n or not all(
                _all_hold(rule.conditions, rule.match, o) for o in streak
            ):
                continue
            reasons.append(streak[0].reason or _describe(rule.conditions, " · "))
            if n > 1:
                reasons.append(f"{n} comprobaciones seguidas")
            if rule.previous:
                # `since` es un prefijo de `observations`: la anterior a la racha es la n-ésima.
                before = observations[n] if len(observations) > n else None
                if before is None or not all(_holds(c, before) for c in rule.previous):
                    continue
                reasons.append(f"antes, {_describe(rule.previous, ' y ')}")
        if rule.min_days_in_status:
            days = (now - status_changed_at) / timedelta(days=1)
            if days < rule.min_days_in_status:
                continue
            reasons.append(f"{int(days)} días en «{STATUS_LABELS[status]}»")
        return Match(rule, " · ".join(reasons))
    return None


# --- Evaluación sobre un activo ----------------------------------------------------------------

_NO_SUGGESTION: dict[str, Any] = {
    "status_suggestion": None,
    "status_suggestion_reason": None,
    "status_suggestion_rule_id": None,
    "status_suggestion_rule": None,
    "status_suggestion_at": None,
}


def clear_suggestion(asset: Asset) -> None:
    for field, value in _NO_SUGGESTION.items():
        setattr(asset, field, value)


async def _observations(db: AsyncSession, asset_id: uuid.UUID, limit: int) -> list[Observation]:
    rows = await db.execute(
        select(ToolRun.started_at, ToolRun.output)
        .where(
            ToolRun.asset_id == asset_id,
            ToolRun.tool_key == OBSERVER,
            ToolRun.status == ToolRunStatus.SUCCESS,
            ToolRun.started_at.is_not(None),
        )
        .order_by(ToolRun.started_at.desc())
        .limit(limit)
    )
    return [
        Observation(started, signals(output), (output or {}).get("reason"))
        for started, output in rows.all()
    ]


async def evaluate(
    db: AsyncSession,
    asset: Asset,
    rules: Sequence[LifecycleRule] | None = None,
    *,
    allow_apply: bool = True,
    now: datetime | None = None,
) -> AssetStatus | None:
    """Evalúa las reglas sobre el activo y aplica el resultado: cambia el estado (devuelve el
    nuevo, para lanzar sus disparadores tras el commit), deja la sugerencia o la quita. No hace
    commit. Con `allow_apply` falso, las reglas de «aplicar» no hacen nada."""
    now = now or datetime.now(UTC)
    if rules is None:
        rules = await list_rules(db, enabled_only=True)
    applicable = [r for r in rules if r.enabled and asset.status.value in r.from_statuses]
    found: Match | None = None
    if applicable:
        limit = max((r.consecutive or 1) + (1 if r.previous else 0) for r in applicable)
        observations = (
            await _observations(db, asset.id, limit)
            if any(r.conditions for r in applicable)
            else []
        )
        found = match(applicable, asset.status, asset.status_changed_at, observations, now)

    if found is None:
        clear_suggestion(asset)
        return None
    rule = found.rule
    if rule.action == RuleAction.APPLY.value:
        if not allow_apply:
            clear_suggestion(asset)
            return None
        return await _apply(db, asset, rule, found.reason)
    if asset.status_suggestion_rule_id != rule.id or asset.status_suggestion != rule.to_status:
        asset.status_suggestion_at = now
    asset.status_suggestion = rule.to_status
    asset.status_suggestion_reason = found.reason
    asset.status_suggestion_rule_id = rule.id
    asset.status_suggestion_rule = rule.name
    return None


async def _apply(db: AsyncSession, asset: Asset, rule: LifecycleRule, reason: str) -> AssetStatus:
    note = f"Automático (regla «{rule.name}»): {reason}"
    change = AssetStatusChange(
        asset_id=asset.id,
        from_status=asset.status,
        to_status=rule.to_status,
        note=note[:STATUS_NOTE_MAX],
    )
    db.add(change)
    await db.flush()
    await db.refresh(change, ["changed_at"])
    asset.status = rule.to_status
    asset.status_changed_at = change.changed_at
    clear_suggestion(asset)
    return rule.to_status


async def evaluate_due(db: AsyncSession, now: datetime | None = None) -> list[uuid.UUID]:
    """Pasada del planificador: los activos que llevan en su estado el tiempo de alguna regla
    activa. Hace commit; devuelve los activos que han cambiado de estado (para sus disparadores)."""
    now = now or datetime.now(UTC)
    rules = await list_rules(db, enabled_only=True)
    timed = [r for r in rules if r.min_days_in_status]
    if not timed:
        return []
    clauses = [
        (Asset.status.in_([AssetStatus(s) for s in r.from_statuses]))
        & (Asset.status_changed_at <= now - timedelta(days=r.min_days_in_status or 0))
        for r in timed
    ]
    assets = (await db.execute(select(Asset).where(or_(*clauses)))).scalars().all()
    changed = [a.id for a in assets if await evaluate(db, a, rules, now=now) is not None]
    await db.commit()
    return changed


async def refresh_suggestions(db: AsyncSession) -> int:
    """Recalcula las sugerencias tras cambiar las reglas (sin aplicar nada). Devuelve cuántos
    activos se han revisado."""
    rules = await list_rules(db, enabled_only=True)
    statuses = [AssetStatus(s) for s in sorted({s for r in rules for s in r.from_statuses})]
    stmt = select(Asset).where(
        or_(Asset.status_suggestion.is_not(None), Asset.status.in_(statuses))
        if statuses
        else Asset.status_suggestion.is_not(None)
    )
    assets = (await db.execute(stmt)).scalars().all()
    for asset in assets:
        await evaluate(db, asset, rules, allow_apply=False)
    await db.commit()
    return len(assets)
