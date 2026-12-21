"""Reglas del ciclo de vida: señales de «¿Sigue en línea?», evaluación (rachas, comprobación
anterior, tiempo en el estado), sugerir o aplicar, y que nada pise un cambio del analista."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.models.asset import Asset, AssetStatus, AssetType
from app.models.asset_status_change import AssetStatusChange
from app.models.lifecycle_rule import LifecycleRule
from app.models.tool import ToolRun, ToolRunStatus, ToolTrigger
from app.schemas.lifecycle import LifecycleRuleWrite
from app.services import lifecycle_service
from app.services.lifecycle_service import Observation, match
from app.tools import ToolResult
from app.tools.liveness import signals
from app.workers import tool_runner

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)
ENTERED = NOW - timedelta(days=2)


def out(status: int | None = 200, **extra) -> dict:
    http = {"status": status, "reachable": status is not None, "final_url": "https://x/"}
    state = "online" if status and status < 400 else "offline"
    return {"dns": "ok", "rdap_status": ["active"], "http": http, "state": state, **extra}


def obs(hours_ago: float, **kw) -> Observation:
    return Observation(NOW - timedelta(hours=hours_ago), signals(out(**kw)), "motivo")


def rule(**kw) -> LifecycleRule:
    base = {
        "id": uuid.uuid4(),
        "name": "Regla",
        "enabled": True,
        "position": 0,
        "from_statuses": ["requested"],
        "to_status": AssetStatus.TAKEN_DOWN,
        "action": "suggest",
        "match": "all",
        "conditions": [{"signal": "http_class", "values": ["4xx"]}],
        "previous": [],
        "consecutive": 1,
        "min_days_in_status": None,
    }
    return LifecycleRule(**(base | kw))


# --- Señales -----------------------------------------------------------------------------------


def test_senales_de_una_respuesta_404():
    s = signals(out(404))
    assert (s["liveness"], s["http_class"], s["http_code"]) == ("offline", "4xx", "404")
    assert (s["dns"], s["rdap_hold"], s["suspended_page"]) == ("ok", "no", "no")


def test_senales_sin_web_comprobada():
    s = signals({"dns": "nxdomain", "rdap_status": ["client hold"], "state": "offline"})
    assert s["http_class"] is None and s["http_code"] is None
    assert (s["dns"], s["rdap_hold"]) == ("nxdomain", "yes")


def test_senales_de_ejecuciones_antiguas():
    # Antes no se guardaban `http.reachable` ni `suspended`.
    old = {
        "dns": "ok",
        "http": {"status": 200, "final_url": "https://x/suspendedpage.cgi"},
        "state": "offline",
        "reason": "La web muestra una página de cuenta suspendida",
    }
    s = signals(old)
    assert (s["http_class"], s["suspended_page"]) == ("2xx", "yes")
    assert signals({"http": {"status": None}, "state": "offline"})["http_class"] == "none"


# --- Evaluación --------------------------------------------------------------------------------


def test_de_2xx_a_4xx_en_dos_comprobaciones_seguidas():
    r = rule(consecutive=2, previous=[{"signal": "http_class", "values": ["2xx"]}])
    history = [obs(1, status=404), obs(7, status=410), obs(13, status=200)]
    found = match([r], AssetStatus.REQUESTED, ENTERED, history, NOW)
    assert found is not None and found.rule is r
    assert "2 comprobaciones seguidas" in found.reason
    # Una sola 4xx no basta.
    assert match([r], AssetStatus.REQUESTED, ENTERED, history[1:], NOW) is None
    # Si antes no era 2xx, no es una caída «de 2xx a 4xx».
    changed = [*history[:2], obs(13, status=503)]
    assert match([r], AssetStatus.REQUESTED, ENTERED, changed, NOW) is None


def test_la_comprobacion_anterior_puede_ser_de_antes_del_estado():
    r = rule(previous=[{"signal": "http_class", "values": ["2xx"]}])
    history = [obs(1, status=404), obs(24 * 3, status=200)]  # la 2xx, antes de entrar
    assert match([r], AssetStatus.REQUESTED, ENTERED, history, NOW) is not None


def test_la_racha_solo_cuenta_comprobaciones_desde_el_cambio_de_estado():
    r = rule()
    assert match([r], AssetStatus.REQUESTED, ENTERED, [obs(24 * 3, status=404)], NOW) is None


def test_solo_aplica_desde_sus_estados_y_si_esta_activa():
    history = [obs(1, status=404)]
    assert match([rule()], AssetStatus.CONFIRMED, ENTERED, history, NOW) is None
    assert match([rule(enabled=False)], AssetStatus.REQUESTED, ENTERED, history, NOW) is None


def test_todas_o_cualquiera():
    conds = [
        {"signal": "http_class", "values": ["4xx"]},
        {"signal": "dns", "values": ["nxdomain"]},
    ]
    history = [obs(1, status=404)]
    assert match([rule(conditions=conds)], AssetStatus.REQUESTED, ENTERED, history, NOW) is None
    assert (
        match([rule(conditions=conds, match="any")], AssetStatus.REQUESTED, ENTERED, history, NOW)
        is not None
    )


def test_manda_la_primera_regla_que_se_cumple():
    first = rule(position=0, to_status=AssetStatus.REJECTED, conditions=[], min_days_in_status=1)
    second = rule(position=1)
    found = match([first, second], AssetStatus.REQUESTED, ENTERED, [obs(1, status=404)], NOW)
    assert found is not None and found.rule is first
    assert "2 días en «Solicitado»" in found.reason


def test_tiempo_en_el_estado():
    r = rule(conditions=[], min_days_in_status=3)
    assert match([r], AssetStatus.REQUESTED, ENTERED, [], NOW) is None
    assert match([r], AssetStatus.REQUESTED, NOW - timedelta(days=3), [], NOW) is not None


# --- Validación --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "data",
    [
        {"to_status": "requested"},  # destino entre los de origen
        {"conditions": []},  # sin condiciones ni tiempo
        {"conditions": [{"signal": "http_class", "values": ["6xx"]}]},
        {"conditions": [{"signal": "http_code", "values": ["99"]}]},
        {"conditions": [{"signal": "inventada", "values": ["x"]}]},
        {"conditions": [], "min_days_in_status": 2, "previous": [
            {"signal": "http_class", "values": ["2xx"]}
        ]},
    ],
)
def test_reglas_no_validas(data):
    base = {
        "name": "R",
        "from_statuses": ["requested"],
        "to_status": "taken_down",
        "conditions": [{"signal": "http_class", "values": ["4xx"]}],
    }
    with pytest.raises(ValidationError):
        LifecycleRuleWrite(**(base | data))


def test_regla_valida_normaliza_valores():
    data = LifecycleRuleWrite(
        name=" Caída ",
        from_statuses=["requested", "requested"],
        to_status="taken_down",
        conditions=[{"signal": "http_code", "values": ["404", " 410", "404"]}],
    )
    assert data.name == "Caída"
    assert data.from_statuses == [AssetStatus.REQUESTED]
    assert data.conditions[0].values == ["404", "410"]


# --- Sobre la BD -------------------------------------------------------------------------------


async def _asset(db, status: AssetStatus, entered: datetime = ENTERED) -> Asset:
    asset = Asset(
        type=AssetType.DOMAIN,
        value=f"{uuid.uuid4().hex[:8]}.com",
        status=status,
        status_changed_at=entered,
    )
    db.add(asset)
    await db.commit()
    return asset


async def _check(db, asset: Asset, started: datetime, status: int) -> None:
    db.add(
        ToolRun(
            tool_key="liveness",
            asset_id=asset.id,
            trigger=ToolTrigger.SCHEDULED,
            status=ToolRunStatus.SUCCESS,
            started_at=started,
            output=out(status, reason=f"La web responde HTTP {status}"),
        )
    )
    await db.commit()


async def _save(db, **kw) -> LifecycleRule:
    r = rule(**kw)
    db.add(r)
    await db.commit()
    return r


async def test_sugerir_deja_la_sugerencia_y_se_quita_si_deja_de_cumplirse(db):
    r = await _save(db, name="Posible caída")
    asset = await _asset(db, AssetStatus.REQUESTED)
    await _check(db, asset, NOW - timedelta(hours=1), 404)
    assert await lifecycle_service.evaluate(db, asset, now=NOW) is None
    assert asset.status_suggestion == AssetStatus.TAKEN_DOWN
    assert (asset.status_suggestion_rule, asset.status_suggestion_rule_id) == ("Posible caída", r.id)
    assert asset.status_suggestion_reason == "La web responde HTTP 404"

    await _check(db, asset, NOW, 200)
    await lifecycle_service.evaluate(db, asset, now=NOW)
    assert asset.status_suggestion is None


async def test_aplicar_cambia_el_estado_con_nota(db):
    await _save(db, name="Caída", action="apply")
    asset = await _asset(db, AssetStatus.REQUESTED)
    await _check(db, asset, NOW - timedelta(hours=1), 404)
    assert await lifecycle_service.evaluate(db, asset, now=NOW) == AssetStatus.TAKEN_DOWN
    await db.commit()
    assert asset.status == AssetStatus.TAKEN_DOWN
    change = (await db.execute(select(AssetStatusChange))).scalar_one()
    assert change.note.startswith("Automático (regla «Caída»): ")


async def test_no_pisa_un_cambio_del_analista_durante_la_comprobacion(db):
    # La comprobación empezó antes de que el analista lo pasara a «Solicitado».
    await _save(db, action="apply")
    asset = await _asset(db, AssetStatus.REQUESTED, entered=NOW - timedelta(minutes=5))
    await _check(db, asset, NOW - timedelta(minutes=10), 404)
    assert await lifecycle_service.evaluate(db, asset, now=NOW) is None
    assert asset.status == AssetStatus.REQUESTED


async def test_recalcular_no_aplica_nada(db):
    await _save(db, action="apply")
    asset = await _asset(db, AssetStatus.REQUESTED)
    await _check(db, asset, NOW - timedelta(hours=1), 404)
    await lifecycle_service.refresh_suggestions(db)
    await db.refresh(asset)
    assert asset.status == AssetStatus.REQUESTED


async def test_borrar_una_regla_quita_sus_sugerencias(db):
    r = await _save(db)
    asset = await _asset(db, AssetStatus.REQUESTED)
    await _check(db, asset, NOW - timedelta(hours=1), 404)
    await lifecycle_service.evaluate(db, asset, now=NOW)
    await db.commit()
    assert await lifecycle_service.delete_rule(db, r.id)
    await db.refresh(asset)
    assert asset.status_suggestion is None


async def test_planificador_aplica_las_reglas_de_tiempo(db):
    await _save(
        db,
        name="Sin respuesta",
        to_status=AssetStatus.REJECTED,
        action="apply",
        conditions=[],
        min_days_in_status=30,
    )
    old = await _asset(db, AssetStatus.REQUESTED, entered=NOW - timedelta(days=31))
    recent = await _asset(db, AssetStatus.REQUESTED, entered=NOW - timedelta(days=5))
    assert await lifecycle_service.evaluate_due(db, now=NOW) == [old.id]
    await db.refresh(old)
    await db.refresh(recent)
    assert (old.status, recent.status) == (AssetStatus.REJECTED, AssetStatus.REQUESTED)


async def test_un_cambio_manual_quita_la_sugerencia(db, monkeypatch):
    from app.schemas.asset import AssetStatusUpdate
    from app.services import asset_service, tool_service

    async def no_dispatch(*_a, **_kw):
        return []

    monkeypatch.setattr(tool_service, "dispatch", no_dispatch)
    await _save(db)
    asset = await _asset(db, AssetStatus.REQUESTED)
    await _check(db, asset, NOW - timedelta(hours=1), 404)
    await lifecycle_service.evaluate(db, asset, now=NOW)
    await db.commit()
    assert asset.status_suggestion is not None
    updated = await asset_service.change_status(
        db, asset, AssetStatusUpdate(status=AssetStatus.TAKEN_DOWN)
    )
    assert updated.status_suggestion is None


# --- Cambio de estado que devuelve una herramienta (ToolResult.status_change) --------------------


async def test_runner_aplica_el_cambio_de_una_herramienta(db):
    asset = await _asset(db, AssetStatus.TAKEN_DOWN)
    result = ToolResult(status_change=(AssetStatus.REACTIVATED, "vuelve"))
    applied = await tool_runner._apply_status_change(db, asset, result, AssetStatus.TAKEN_DOWN)
    await db.commit()
    assert applied == AssetStatus.REACTIVATED
    assert asset.status == AssetStatus.REACTIVATED


async def test_runner_no_pisa_un_cambio_del_analista_durante_la_ejecucion(db):
    asset = await _asset(db, AssetStatus.DISCARDED)
    result = ToolResult(status_change=(AssetStatus.REACTIVATED, "vuelve"))
    applied = await tool_runner._apply_status_change(db, asset, result, AssetStatus.TAKEN_DOWN)
    assert applied is None
    assert asset.status == AssetStatus.DISCARDED
