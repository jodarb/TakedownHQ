"""IOCs propuestos de un activo (ioc_suggestion_service) y filtro de la lista de activos por estado
de vida. Usan la BD de pruebas."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.models.asset import Asset, AssetType
from app.models.ioc import Ioc, IocSighting
from app.models.tool import ToolRun, ToolRunStatus, ToolTrigger
from app.models.web_capture import WebCapture
from app.schemas.ioc import IocCreate
from app.services import asset_service, ioc_service, ioc_suggestion_service

NOW = datetime.now(UTC)
BOT_TOKEN = "123456789:AAAbbbcccdddeeefffggghhhiiijjjkkk"


async def add_run(db, asset, tool_key: str, output: dict | None = None, *, ago=timedelta(0)) -> ToolRun:
    run = ToolRun(
        tool_key=tool_key,
        asset_id=asset.id,
        trigger=ToolTrigger.MANUAL,
        status=ToolRunStatus.SUCCESS,
        output=output,
        finished_at=NOW - ago,
    )
    db.add(run)
    await db.flush()
    return run


@pytest.fixture
async def asset(db):
    """Dominio con DNS, una web con análisis de phishing y TLS, y una ejecución de dirbuster."""
    asset = Asset(
        type=AssetType.DOMAIN,
        value="phish-banco.com",
        dns_records={"A": ["203.0.113.10"], "AAAA": ["2001:db8::10"], "MX": ["10 mx.phish-banco.com."]},
    )
    db.add(asset)
    await db.flush()
    await add_run(db, asset, "dns", ago=timedelta(days=1))
    dns_run = await add_run(db, asset, "dns")
    web_run = await add_run(db, asset, "web")
    old = WebCapture(
        asset_id=asset.id,
        tool_run_id=web_run.id,
        host="phish-banco.com",
        captured_at=NOW - timedelta(days=2),
        reachable=True,
        final_url="https://phish-banco.com/antiguo",
        redirect_chain=[],
    )
    latest = WebCapture(
        asset_id=asset.id,
        tool_run_id=web_run.id,
        host="phish-banco.com",
        captured_at=NOW,
        reachable=True,
        final_url="https://phish-banco.com/login",
        redirect_chain=[],
        analysis={
            "indicators": [
                {"kind": "telegram_bot", "value": BOT_TOKEN, "label": "Bot de Telegram"},
                {"kind": "form_service", "value": "https://formspree.io/f/abc", "label": "Servicio de formularios"},
            ],
            "data_destinations": [{"url": "https://exfil.example/recv.php", "method": "POST"}],
            "third_party_hosts": [["fonts.googleapis.com", 3]],
        },
        tls={"foreign_sans": ["otro-kit.net"]},
    )
    db.add_all([old, latest])
    await add_run(
        db,
        asset,
        "dirbuster",
        {"archives": ["https://phish-banco.com/kit.zip"], "admin_panels": ["https://phish-banco.com/admin/"]},
    )
    await db.commit()
    asset.dns_run_id = dns_run.id  # Para comprobarlo en los tests.
    asset.web_run_id = web_run.id
    return asset


def keyed(items):
    return {(s.type.value, s.value): s for s in items}


async def test_propone_lo_que_han_encontrado_las_herramientas(db, asset):
    items = keyed(await ioc_suggestion_service.suggestions(db, asset))
    assert set(items) == {
        ("ip", "203.0.113.10"),
        ("ip", "2001:db8::10"),
        ("url", "https://phish-banco.com/login"),
        ("telegram_bot", BOT_TOKEN),
        ("url", "https://formspree.io/f/abc"),
        ("url", "https://exfil.example/recv.php"),
        ("domain", "otro-kit.net"),
        ("url", "https://phish-banco.com/kit.zip"),
        ("url", "https://phish-banco.com/admin/"),
    }


async def test_cada_propuesta_lleva_su_herramienta_contexto_y_ejecucion(db, asset):
    items = keyed(await ioc_suggestion_service.suggestions(db, asset))
    ip = items[("ip", "203.0.113.10")]
    assert (ip.source, ip.context, ip.tool_run_id) == ("dns", "DNS · A", asset.dns_run_id)
    root = items[("url", "https://phish-banco.com/login")]
    assert (root.source, root.context) == ("web", "URL raíz del dominio")
    assert items[("domain", "otro-kit.net")].context == "Certificado TLS de phish-banco.com"
    bot = items[("telegram_bot", BOT_TOKEN)]
    assert bot.context == "Web · phish-banco.com · Bot de Telegram"
    assert items[("url", "https://phish-banco.com/kit.zip")].source == "dirbuster"


async def test_usa_la_ultima_captura_y_no_propone_terceros(db, asset):
    values = {s.value for s in await ioc_suggestion_service.suggestions(db, asset)}
    assert "https://phish-banco.com/antiguo" not in values
    assert "fonts.googleapis.com" not in values


async def test_propone_lo_que_solo_ve_otro_user_agent(db, asset):
    """Un kit que solo se enseña a móviles: su URL final y sus indicadores están en la variante."""
    latest = (
        await db.execute(
            select(WebCapture).where(WebCapture.final_url == "https://phish-banco.com/login")
        )
    ).scalar_one()
    latest.ua_variants = [
        {
            "label": "Safari · iPhone",
            "reachable": True,
            "final_url": "https://phish-banco.com/m/login",
            "analysis": {
                "indicators": [
                    {"kind": "webhook", "value": "https://discord.com/api/webhooks/1/x"}
                ],
                "data_destinations": [],
            },
        }
    ]
    await db.commit()
    items = keyed(await ioc_suggestion_service.suggestions(db, asset))
    final = items[("url", "https://phish-banco.com/m/login")]
    assert final.context == "URL raíz del dominio · Safari · iPhone"
    hook = items[("webhook", "https://discord.com/api/webhooks/1/x")]
    assert hook.context.startswith("Web · phish-banco.com · Safari · iPhone")


async def test_no_propone_lo_ya_marcado_en_el_activo(db, asset):
    await ioc_service.mark(db, IocCreate(type="ip", value="203.0.113.10", asset_id=asset.id))
    values = {s.value for s in await ioc_suggestion_service.suggestions(db, asset)}
    assert "203.0.113.10" not in values


async def test_aceptar_algunas_las_marca_con_su_origen(db, asset):
    marked = await ioc_suggestion_service.accept(
        db, asset, {("ip", "203.0.113.10"), ("domain", "no-propuesto.com")}
    )
    assert marked == 1  # Lo que no está entre las propuestas se ignora.
    sighting = (await db.execute(select(IocSighting).join(Ioc).where(Ioc.value == "203.0.113.10"))).scalar_one()
    assert (sighting.source, sighting.tool_run_id, sighting.context) == ("dns", asset.dns_run_id, "DNS · A")
    assert sighting.asset_id == asset.id
    assert await db.scalar(select(Ioc).where(Ioc.value == "no-propuesto.com")) is None


async def test_aceptar_todas(db, asset):
    assert await ioc_suggestion_service.accept(db, asset, None) == 9
    assert await ioc_suggestion_service.suggestions(db, asset) == []


async def test_activo_sin_datos_no_tiene_propuestas(db):
    asset = Asset(type=AssetType.URL, value="https://nada.example/")
    db.add(asset)
    await db.commit()
    assert await ioc_suggestion_service.suggestions(db, asset) == []


# --- Filtro por estado de vida -------------------------------------------------------------


@pytest.mark.parametrize(
    ("liveness", "expected"),
    [
        ("online", {"online.com"}),
        ("offline", {"offline.com"}),
        ("unknown", {"unknown.com"}),
        ("unchecked", {"nunca.com"}),
        (None, {"online.com", "offline.com", "unknown.com", "nunca.com"}),
    ],
)
async def test_filtro_por_estado_de_vida(db, liveness, expected):
    for value, state in [
        ("online.com", "online"),
        ("offline.com", "offline"),
        ("unknown.com", "unknown"),
        ("nunca.com", None),
    ]:
        db.add(Asset(type=AssetType.DOMAIN, value=value, liveness_state=state))
    await db.commit()
    total, items = await asset_service.list_assets(db, liveness=liveness)
    assert {a.value for a in items} == expected
    assert total == len(expected)
