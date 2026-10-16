"""Reactivación automática: «¿Sigue en línea?» pasa a «Reactivado» un activo retirado que vuelve a
estar en línea aunque el cambio automático esté desactivado; «Retirado» sigue dependiendo de
`auto_status`. El runner solo aplica el cambio si el activo sigue en el estado con el que la
herramienta lo decidió."""

import uuid

import pytest
from sqlalchemy import select

from app.models.asset import Asset, AssetStatus, AssetType
from app.models.asset_status_change import AssetStatusChange
from app.tools import AssetSnapshot, ToolResult, liveness
from app.workers import tool_runner

TOOL = liveness.LivenessTool()


@pytest.fixture
def online(monkeypatch):
    monkeypatch.setattr(liveness, "_dns", lambda host: ("ok", None))
    monkeypatch.setattr(liveness, "_rdap_status", lambda host: (["active"], None))
    monkeypatch.setattr(
        liveness,
        "_http",
        lambda target, egress: {"reachable": True, "status": 200, "final_url": f"https://{target}/"},
    )


@pytest.fixture
def offline(monkeypatch):
    monkeypatch.setattr(liveness, "_dns", lambda host: ("nxdomain", None))
    monkeypatch.setattr(liveness, "_rdap_status", lambda host: (None, None))


def snapshot(status: AssetStatus) -> AssetSnapshot:
    return AssetSnapshot(
        id=uuid.uuid4(),
        type=AssetType.DOMAIN,
        value="ejemplo.com",
        status=status,
        whois_created_at=None,
        registrar=None,
        subdomain_count=None,
        subdomains=None,
        dns_records=None,
    )


def test_retirado_que_vuelve_se_reactiva_sin_cambio_automatico(online):
    result = TOOL.run(snapshot(AssetStatus.TAKEN_DOWN), {"auto_status": 0}, {})
    assert result.status_change is not None
    assert result.status_change[0] == AssetStatus.REACTIVATED


def test_caido_solo_sugiere_retirado_sin_cambio_automatico(offline):
    result = TOOL.run(snapshot(AssetStatus.REQUESTED), {"auto_status": 0}, {})
    assert result.output["suggestion"] == AssetStatus.TAKEN_DOWN.value
    assert result.status_change is None


def test_caido_pasa_a_retirado_con_cambio_automatico(offline):
    result = TOOL.run(snapshot(AssetStatus.REQUESTED), {"auto_status": 1}, {})
    assert result.status_change is not None
    assert result.status_change[0] == AssetStatus.TAKEN_DOWN


async def _asset(db, status: AssetStatus) -> Asset:
    asset = Asset(type=AssetType.DOMAIN, value=f"{uuid.uuid4().hex[:8]}.com", status=status)
    db.add(asset)
    await db.commit()
    return asset


async def test_runner_aplica_la_reactivacion(db):
    asset = await _asset(db, AssetStatus.TAKEN_DOWN)
    result = ToolResult(status_change=(AssetStatus.REACTIVATED, "vuelve"))
    applied = await tool_runner._apply_status_change(db, asset, result, AssetStatus.TAKEN_DOWN)
    await db.commit()
    assert applied == AssetStatus.REACTIVATED
    assert asset.status == AssetStatus.REACTIVATED
    changes = (await db.execute(select(AssetStatusChange))).scalars().all()
    assert [(c.from_status, c.to_status) for c in changes] == [
        (AssetStatus.TAKEN_DOWN, AssetStatus.REACTIVATED)
    ]


async def test_runner_no_pisa_un_cambio_del_analista_durante_la_ejecucion(db):
    # La herramienta vio «Retirado», pero el analista lo descartó mientras se ejecutaba.
    asset = await _asset(db, AssetStatus.DISCARDED)
    result = ToolResult(status_change=(AssetStatus.REACTIVATED, "vuelve"))
    applied = await tool_runner._apply_status_change(db, asset, result, AssetStatus.TAKEN_DOWN)
    assert applied is None
    assert asset.status == AssetStatus.DISCARDED
