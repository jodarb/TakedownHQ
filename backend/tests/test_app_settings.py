"""Configuración general (app_settings): valores por defecto, validación y su efecto en la medida de
seguridad de las periódicas, el TLP de los IOCs nuevos y el aviso de registro reciente."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.models.asset import Asset, AssetType
from app.models.ioc import Tlp
from app.models.schedule import AssetToolSchedule, ScheduleSource, ScheduleStop
from app.schemas.app_settings import AppSettingsUpdate
from app.schemas.ioc import IocCreate
from app.services import (
    ioc_service,
    schedule_service,
    settings_service,
    takedown_service,
    tool_service,
)

NOW = datetime.now(UTC)


@pytest.fixture(autouse=True)
def no_queue(monkeypatch):
    monkeypatch.setattr(tool_service.celery_app, "send_task", lambda *a, **kw: None)


async def configure(db, **fields) -> None:
    current = AppSettingsUpdate.model_validate(await settings_service.get(db), from_attributes=True)
    await settings_service.update(db, current.model_copy(update=fields))


async def test_valores_por_defecto(db):
    row = await settings_service.get(db)
    assert row.schedule_inactivity_days == 30
    assert row.recent_registration_days == 90
    assert row.evidence_max_mb == 50
    assert row.ioc_default_tlp == "amber"
    assert row.access_log_days == 30
    assert row.allow_direct_egress is True


def test_rechaza_valores_fuera_de_rango():
    with pytest.raises(ValidationError):
        AppSettingsUpdate(
            schedule_inactivity_days=0,
            recent_registration_days=90,
            evidence_max_mb=50,
            ioc_default_tlp=Tlp.AMBER,
            access_log_days=30,
            allow_direct_egress=True,
        )


async def test_dias_de_inactividad_configurables(db):
    await configure(db, schedule_inactivity_days=7)
    asset = Asset(type=AssetType.DOMAIN, value=f"{uuid.uuid4().hex[:8]}.com")
    asset.status_changed_at = NOW - timedelta(days=8)
    db.add(asset)
    await db.commit()
    db.add(
        AssetToolSchedule(
            asset_id=asset.id,
            tool_key="whois",
            source=ScheduleSource.ASSET,
            interval_hours=6,
            next_run_at=NOW - timedelta(minutes=1),
            started_at=NOW - timedelta(days=8),
        )
    )
    await db.commit()
    # Con 30 días (por defecto) seguiría en marcha; con 7, la medida de seguridad la apaga.
    assert await tool_service.schedule_due(db) == 0
    row = await schedule_service.get(db, asset.id, "whois")
    assert row.stopped_reason == ScheduleStop.INACTIVITY


async def test_tlp_por_defecto_de_los_iocs_nuevos(db):
    await configure(db, ioc_default_tlp=Tlp.GREEN)
    ioc = await ioc_service.mark(db, IocCreate(type="ip", value="203.0.113.7"))
    assert ioc.tlp == "green"
    # Un TLP explícito manda sobre el de la configuración.
    ioc = await ioc_service.mark(db, IocCreate(type="ip", value="203.0.113.8", tlp=Tlp.RED))
    assert ioc.tlp == "red"


async def test_dias_de_registro_reciente_configurables(db, monkeypatch):
    monkeypatch.setattr(
        takedown_service.provider_service, "list_providers", _no_providers, raising=True
    )
    asset = Asset(
        type=AssetType.DOMAIN,
        value="reciente.com",
        whois_created_at=NOW - timedelta(days=60),
    )
    assert (await takedown_service.routes_for(db, asset)).context.recently_registered is True
    await configure(db, recent_registration_days=30)
    assert (await takedown_service.routes_for(db, asset)).context.recently_registered is False


async def _no_providers(*_args, **_kwargs):
    return []
