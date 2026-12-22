"""Rotación de user agents elegible: todos o solo el principal, por configuración de la
herramienta (automáticas y periódicas) o al lanzarla a mano; y «¿Sigue en línea?» con varios
user agents."""

import pytest

from app.models.asset import Asset, AssetStatus, AssetType
from app.models.tool import ToolConfig
from app.models.web_capture import WebCapture
from app.schemas.tool import ToolConfigUpdate
from app.services import tool_service
from app.services.web_capture_service import compare
from app.tools import liveness
from app.tools.base import AssetSnapshot
from app.tools.user_agents import resolve
from app.workers.tool_runner import select_user_agents

AGENTS = resolve([])


@pytest.fixture(autouse=True)
def no_queue(monkeypatch):
    monkeypatch.setattr(tool_service.celery_app, "send_task", lambda *a, **kw: None)


# --- Qué lista recibe la herramienta -------------------------------------------------------------


def test_por_defecto_rota():
    assert select_user_agents(None, None, AGENTS) == AGENTS
    assert select_user_agents(None, ToolConfig(ua_rotation=True), AGENTS) == AGENTS


def test_configuracion_solo_el_principal():
    assert select_user_agents(None, ToolConfig(ua_rotation=False), AGENTS) == AGENTS[:1]


def test_lo_elegido_a_mano_manda_sobre_la_configuracion():
    assert select_user_agents(True, ToolConfig(ua_rotation=False), AGENTS) == AGENTS
    assert select_user_agents(False, ToolConfig(ua_rotation=True), AGENTS) == AGENTS[:1]


# --- Ejecución manual y configuración ------------------------------------------------------------


async def asset(db) -> Asset:
    row = Asset(type=AssetType.DOMAIN, value="ejemplo.com")
    db.add(row)
    await db.commit()
    return row


async def test_la_ejecucion_manual_guarda_la_eleccion(db):
    a = await asset(db)
    run = await tool_service.run_manually(db, a, "web", {"ua_rotation": False})
    assert run.params == {"ua_rotation": False}
    run = await tool_service.run_manually(db, a, "liveness", {"ua_rotation": True})
    assert run.params == {"ua_rotation": True}


async def test_no_se_guarda_en_herramientas_sin_user_agents_ni_si_no_es_booleano(db):
    a = await asset(db)
    assert (await tool_service.run_manually(db, a, "whois", {"ua_rotation": False})).params is None
    assert (await tool_service.run_manually(db, a, "web", {"ua_rotation": "no"})).params is None


async def test_la_configuracion_guarda_la_rotacion(db):
    config = await tool_service.update_config(
        db, "liveness", ToolConfigUpdate(enabled=True, ua_rotation=False)
    )
    assert config.ua_rotation is False
    # En las que no visitan con user agents no se puede quitar (no aplica).
    config = await tool_service.update_config(
        db, "whois", ToolConfigUpdate(enabled=True, ua_rotation=False)
    )
    assert config.ua_rotation is True


# --- Cambios entre capturas con y sin rotación ---------------------------------------------------


def test_pasar_a_solo_el_principal_no_es_un_cambio():
    prev = WebCapture(
        reachable=True,
        final_url="https://ejemplo.com/",
        status_code=200,
        title="Inicio",
        text_hash="t",
        visual_hash="0" * 16,
        user_agents_checked=["Chrome", "iPhone"],
        ua_variants=[{"label": "iPhone"}],
    )
    cur = {
        "reachable": True,
        "final_url": "https://ejemplo.com/",
        "status": 200,
        "title": "Inicio",
        "text_hash": "t",
        "visual_hash": "0" * 16,
        "user_agents_checked": ["Chrome"],
        "ua_variants": [],
    }
    assert compare(prev, cur) == (False, None)


# --- ¿Sigue en línea? con varios user agents ------------------------------------------------------


def snapshot() -> AssetSnapshot:
    import uuid

    return AssetSnapshot(
        id=uuid.uuid4(),
        type=AssetType.DOMAIN,
        value="kit.example",
        status=AssetStatus.REQUESTED,
        whois_created_at=None,
        registrar=None,
        subdomain_count=None,
        subdomains=None,
        dns_records=None,
    )


@pytest.fixture
def http(monkeypatch):
    """Sustituye la red: DNS y RDAP correctos; el HTTP lo da cada test."""
    monkeypatch.setattr(liveness, "_dns", lambda host: ("ok", None))
    monkeypatch.setattr(liveness, "_rdap_status", lambda host: ([], None))
    sent: dict = {}

    def use(result: dict):
        def fake(target, egress, agents=None):
            sent["agents"] = agents
            return result

        monkeypatch.setattr(liveness, "_http", fake)
        return sent

    return use


def visit(label: str, status: int | None, reachable: bool = True) -> dict:
    return {"label": label, "status": status, "reachable": reachable, "final_url": "https://kit.example/"}


def run(agents=AGENTS):
    return liveness.LivenessTool().run(snapshot(), {}, {"user_agents": agents})


def test_en_linea_solo_para_el_movil(http):
    sent = http({**visit("Chrome", 404), "variants": [visit("iPhone", 200)]})
    result = run()
    assert sent["agents"] == AGENTS
    assert result.output["state"] == "online"
    assert result.output["online_only_with"] == "iPhone"
    assert result.output["http"]["user_agent"] == "iPhone"
    assert "con iPhone" in result.output["reason"] and "HTTP 404" in result.output["reason"]
    assert liveness.signals(result.output)["http_class"] == "2xx"


def test_fuera_de_linea_si_ninguno_la_ve(http):
    http({**visit("Chrome", 404), "variants": [visit("iPhone", 404), visit("Bot", None, False)]})
    result = run()
    assert result.output["state"] == "offline"
    assert result.output["reason"] == "La web responde HTTP 404 (con los 3 user agents)"
    assert len(result.output["http_by_user_agent"]) == 3
    # La señal es la del principal.
    assert liveness.signals(result.output)["http_code"] == "404"


def test_principal_en_linea(http):
    http({**visit("Chrome", 200), "variants": []})
    result = run()
    assert result.output["state"] == "online"
    assert "online_only_with" not in result.output
    assert result.output["reason"] == "La web responde HTTP 200"


def test_sin_rotacion_como_antes(http):
    sent = http(visit("Chrome", 503))
    result = liveness.LivenessTool().run(snapshot(), {}, {})
    assert sent["agents"] is None
    assert result.output["state"] == "offline"
    assert result.output["reason"] == "La web responde HTTP 503"
    assert "http_by_user_agent" not in result.output
