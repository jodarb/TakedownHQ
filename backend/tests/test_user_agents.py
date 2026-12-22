"""Rotación de user agents (tools/user_agents.py): lista efectiva, qué variantes se guardan, su
efecto en la detección de cambios y la validación de los añadidos en la configuración."""

import pytest
from pydantic import ValidationError

from app.models.web_capture import WebCapture
from app.schemas.app_settings import AppSettingsRead, AppSettingsUpdate, UserAgentEntry
from app.services import settings_service
from app.services.web_capture_service import compare
from app.tools.user_agents import (
    DEFAULT_USER_AGENTS,
    MAX_EXTRA,
    TEXT_THRESHOLD,
    differences,
    distinct_variants,
    resolve,
)
from app.tools.web import finish_capture, reachable_any

BASE = "0" * 16


def bits(n: int) -> str:
    """Hash de 64 bits a `n` de distancia de BASE."""
    return format((1 << n) - 1, "016x")


def visit(**overrides) -> dict:
    data = {
        "reachable": True,
        "final_url": "https://ejemplo.com/",
        "status": 200,
        "title": "Inicio",
        "text_simhash": BASE,
        "visual_hash": BASE,
        "mobile": False,
        "analysis": {"critical": [], "indicators": []},
    }
    return {**data, **overrides}


# --- Lista efectiva ------------------------------------------------------------------------------


def test_por_defecto_y_despues_los_añadidos():
    extra = [{"label": "Edge", "user_agent": "Mozilla/5.0 Edg/143", "mobile": False}]
    agents = resolve(extra)
    assert [a["label"] for a in agents[: len(DEFAULT_USER_AGENTS)]] == [
        d["label"] for d in DEFAULT_USER_AGENTS
    ]
    assert agents[-1] == extra[0]


def test_no_repite_etiqueta_ni_user_agent_de_los_de_por_defecto():
    default = DEFAULT_USER_AGENTS[1]
    extra = [
        {"label": default["label"].upper(), "user_agent": "Otro/1.0 navegador"},
        {"label": "Copia", "user_agent": default["user_agent"]},
    ]
    assert len(resolve(extra)) == len(DEFAULT_USER_AGENTS)


def test_el_principal_es_de_escritorio():
    assert DEFAULT_USER_AGENTS[0]["mobile"] is False


# --- ¿Ve algo distinto? --------------------------------------------------------------------------


def test_mismo_contenido():
    assert differences(visit(), visit()) == []


def test_otra_url_final_es_cloaking():
    assert differences(visit(), visit(final_url="https://google.com/"))[0].startswith("URL final")


def test_solo_responde_a_este_user_agent():
    assert differences(visit(reachable=False), visit()) == ["Responde"]


def test_los_dos_sin_respuesta_no_es_distinto():
    assert differences(visit(reachable=False), visit(reachable=False)) == []


def test_pide_datos_que_el_principal_no():
    other = visit(analysis={"critical": ["password"], "indicators": []})
    assert differences(visit(), other) == ["Pide además: password"]


def test_texto_muy_distinto():
    assert differences(visit(), visit(text_simhash=bits(TEXT_THRESHOLD)))


def test_texto_casi_igual_no_cuenta():
    assert differences(visit(), visit(text_simhash=bits(TEXT_THRESHOLD - 1))) == []


def test_el_aspecto_no_cuenta_entre_movil_y_escritorio():
    # Una web adaptable se ve distinta en móvil aunque el contenido sea el mismo.
    assert differences(visit(), visit(mobile=True, visual_hash=bits(40))) == []


def test_el_aspecto_cuenta_entre_dos_de_escritorio():
    assert differences(visit(), visit(visual_hash=bits(40)))


RAW_LOGIN = {
    "forms": [
        {
            "action": "/login",
            "method": "post",
            "fields": [{"tag": "input", "type": "password", "name": "pass"}],
        }
    ]
}


# --- Variantes que se guardan --------------------------------------------------------------------


def test_solo_las_distintas_y_sin_repetir_entre_ellas():
    iphone = visit(label="iPhone", mobile=True, final_url="https://kit.example/login")
    android = visit(label="Android", mobile=True, final_url="https://kit.example/login")
    bot = visit(label="Googlebot")
    chosen = distinct_variants(visit(label="Chrome"), [iphone, android, bot])
    assert [v["label"] for v in chosen] == ["iPhone"]
    assert chosen[0]["differences"]


def test_finish_capture_analiza_las_variantes_y_quita_las_iguales():
    cap = visit(
        label="Chrome",
        host="ejemplo.com",
        analysis=None,
        variants=[
            visit(label="iPhone", mobile=True, title="Accede a tu banco", analysis=RAW_LOGIN),
            visit(label="Googlebot", analysis=None),
        ],
    )
    finish_capture(cap, "ejemplo.com", "ejemplo.com")
    assert "variants" not in cap
    assert cap["user_agents_checked"] == ["Chrome", "iPhone", "Googlebot"]
    assert [v["label"] for v in cap["ua_variants"]] == ["iPhone"]
    assert cap["ua_variants"][0]["analysis"]["critical"] == ["password"]


def test_una_web_que_solo_responde_al_movil_tiene_web():
    cap = visit(reachable=False, ua_variants=[visit(label="iPhone")])
    assert reachable_any(cap)


# --- Detección de cambios entre capturas ---------------------------------------------------------


def previous(**overrides) -> WebCapture:
    data = {
        "reachable": True,
        "final_url": "https://ejemplo.com/",
        "status_code": 200,
        "title": "Inicio",
        "text_hash": "t",
        "visual_hash": BASE,
        "user_agents_checked": ["Chrome", "iPhone"],
        "ua_variants": [],
    }
    return WebCapture(**{**data, **overrides})


def current(**overrides) -> dict:
    data = {**visit(), "text_hash": "t", "user_agents_checked": ["Chrome", "iPhone"]}
    return {**data, "ua_variants": [], **overrides}


def test_aparece_contenido_distinto_para_un_user_agent():
    changed, summary = compare(previous(), current(ua_variants=[{"label": "iPhone"}]))
    assert changed
    assert "Contenido distinto con: iPhone" in summary


def test_desaparece_el_contenido_distinto():
    changed, summary = compare(previous(ua_variants=[{"label": "iPhone"}]), current())
    assert changed
    assert "Ya no hay contenido distinto con: iPhone" in summary


def test_la_primera_captura_con_rotacion_no_es_un_cambio():
    prev = previous(user_agents_checked=[])
    assert compare(prev, current(ua_variants=[{"label": "iPhone"}])) == (False, None)


def test_principal_sin_respuesta_pero_cambian_las_variantes():
    prev = previous(reachable=False)
    changed, summary = compare(prev, current(reachable=False, ua_variants=[{"label": "iPhone"}]))
    assert changed
    assert "iPhone" in summary


# --- Configuración -------------------------------------------------------------------------------


def settings(**overrides) -> AppSettingsUpdate:
    data = {
        "schedule_inactivity_days": 30,
        "recent_registration_days": 90,
        "evidence_max_mb": 50,
        "ioc_default_tlp": "amber",
        "access_log_days": 30,
    }
    return AppSettingsUpdate(**{**data, **overrides})


def test_rechaza_etiqueta_de_uno_por_defecto():
    with pytest.raises(ValidationError):
        settings(
            extra_user_agents=[
                {"label": DEFAULT_USER_AGENTS[0]["label"], "user_agent": "Otro navegador/1.0"}
            ]
        )


def test_rechaza_repetidos_y_no_ascii():
    entry = {"label": "Edge", "user_agent": "Mozilla/5.0 Edg/143"}
    with pytest.raises(ValidationError):
        settings(extra_user_agents=[entry, {**entry, "label": "Edge 2"}])
    with pytest.raises(ValidationError):
        UserAgentEntry(label="Edge", user_agent="Mozilla/5.0 añadido")
    with pytest.raises(ValidationError):
        UserAgentEntry(label="Edge\nX", user_agent="Mozilla/5.0 algo")
    assert UserAgentEntry(label="Móvil · Edge", user_agent="Mozilla/5.0 algo").label
    with pytest.raises(ValidationError):
        UserAgentEntry(label="Edge", user_agent="Mozilla/5.0\nX-Inyectada: 1")


def test_rechaza_demasiados():
    many = [{"label": f"UA {i}", "user_agent": f"Navegador/{i}.0 prueba"} for i in range(MAX_EXTRA + 1)]
    with pytest.raises(ValidationError):
        settings(extra_user_agents=many)


async def test_se_guardan_y_se_usan(db):
    entry = {"label": "Edge", "user_agent": "Mozilla/5.0 Edg/143", "mobile": False}
    await settings_service.update(db, settings(extra_user_agents=[entry]))
    agents = await settings_service.user_agents(db)
    assert agents[-1] == entry
    read = AppSettingsRead.model_validate(await settings_service.get(db), from_attributes=True)
    assert len(read.default_user_agents) == len(DEFAULT_USER_AGENTS)
    # Un cliente que no los envía no los borra.
    await settings_service.update(db, settings())
    assert (await settings_service.get(db)).extra_user_agents == [entry]


# --- Guardado y lectura ---------------------------------------------------------------------------


@pytest.fixture
async def api(db, monkeypatch, tmp_path):
    from app.core.config import settings as app_settings
    from app.core.database import get_db
    from app.main import app

    monkeypatch.setattr(app_settings, "captures_dir", str(tmp_path))

    async def override():
        yield db

    app.dependency_overrides[get_db] = override
    try:
        yield app
    finally:
        app.dependency_overrides.pop(get_db, None)


async def test_la_variante_se_guarda_con_su_captura_y_se_sirve(db, api):
    import base64

    from httpx import ASGITransport, AsyncClient

    from app.core import security
    from app.models.asset import Asset, AssetType
    from app.models.tool import ToolRun, ToolRunStatus, ToolTrigger
    from app.models.user import User, UserRole
    from app.schemas.web_capture import WebCaptureRead
    from app.services import web_capture_service
    from app.workers.tool_runner import _store_captures

    asset = Asset(type=AssetType.DOMAIN, value="ejemplo.com")
    db.add(asset)
    db.add(
        User(
            username="ana",
            role=UserRole.ANALYST.value,
            password_hash=security.hash_password("contraseña-de-prueba"),
            must_change_password=False,
        )
    )
    await db.flush()
    run = ToolRun(
        tool_key="web",
        asset_id=asset.id,
        trigger=ToolTrigger.MANUAL,
        status=ToolRunStatus.RUNNING,
    )
    db.add(run)
    await db.flush()
    main_png, variant_png = b"\x89PNG principal", b"\x89PNG iphone"
    cap = visit(
        host="ejemplo.com",
        label="Chrome",
        screenshot_b64=base64.b64encode(main_png).decode(),
        variants=[
            visit(
                label="iPhone",
                user_agent="Mozilla/5.0 (iPhone)",
                mobile=True,
                final_url="https://kit.example/login",
                screenshot_b64=base64.b64encode(variant_png).decode(),
                analysis=RAW_LOGIN,
            )
        ],
    )
    finish_capture(cap, "ejemplo.com", "ejemplo.com")
    await _store_captures(db, asset, run, [cap])
    await db.commit()

    row = await web_capture_service.latest_for(db, asset.id, "ejemplo.com", None)
    read = WebCaptureRead.model_validate(row)
    assert read.user_agent == "Chrome"
    assert read.user_agents_checked == ["Chrome", "iPhone"]
    [variant] = read.ua_variants
    assert variant.label == "iPhone" and variant.mobile
    assert variant.analysis["critical"] == ["password"]
    assert variant.screenshot_url.endswith(f"/web-captures/{row.id}/screenshot?variant=0")
    assert "screenshot_path" not in variant.model_dump()

    async with AsyncClient(transport=ASGITransport(app=api), base_url="https://test") as c:
        res = await c.post(
            "/api/v1/auth/login",
            json={"username": "ana", "password": "contraseña-de-prueba"},
        )
        assert res.status_code == 200
        assert (await c.get(f"/api/v1/web-captures/{row.id}/screenshot")).content == main_png
        res = await c.get(f"/api/v1/web-captures/{row.id}/screenshot?variant=0")
        assert res.content == variant_png
        assert (await c.get(f"/api/v1/web-captures/{row.id}/screenshot?variant=1")).status_code == 404
