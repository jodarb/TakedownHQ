"""Contenido descargable: resumen de la herramienta a partir de la respuesta del contenedor, ficheros
guardados como evidencia, hash propuesto como IOC y webs de un dominio ya registradas como activos
URL. Sin red; los que necesitan BD usan la de pruebas."""

import base64
import hashlib
from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.models.asset import Asset, AssetType
from app.models.evidence import Evidence
from app.models.ioc import IocType
from app.models.tool import ToolRun, ToolRunStatus, ToolTrigger
from app.models.web_capture import WebCapture
from app.services import asset_service, evidence_service, ioc_suggestion_service
from app.tools.download import DownloadTool

CONTENT = b"PK\x03\x04 fichero de prueba"
SHA256 = hashlib.sha256(CONTENT).hexdigest()


def _file_response(**extra) -> dict:
    return {
        "target": "https://drive.google.com/file/d/abcdefghijkl/view",
        "platform": "Google Drive",
        "final_url": "https://drive.usercontent.google.com/download?id=abcdefghijkl",
        "status": 200,
        "error": None,
        "is_file": True,
        "filename": "factura.apk",
        "mime": "application/vnd.android.package-archive",
        "kind": "Aplicación de Android (APK)",
        "declared_type": "application/octet-stream",
        "macros": False,
        "executable": True,
        "zip_entries": {"count": 3, "sample": ["AndroidManifest.xml", "classes.dex", "res/"]},
        "too_large": False,
        "size": len(CONTENT),
        "sha256": SHA256,
        "sha1": "x",
        "md5": "y",
        "content_b64": base64.b64encode(CONTENT).decode(),
        **extra,
    }


def test_file_is_summarised_and_kept_as_evidence():
    result = DownloadTool.result_from(_file_response(), max_mb=25)
    assert result.output["is_file"] is True
    assert result.output["kind"] == "Aplicación de Android (APK)"
    assert result.output["sha256"] == SHA256
    assert result.output["zip_entries"] == 3
    assert "content_b64" not in result.output  # el fichero no va al resumen de la ejecución
    [file] = result.files
    assert file["sha256"] == SHA256
    assert file["filename"] == "factura.apk"
    assert "APK" in file["title"]


def test_too_large_has_no_hash_nor_evidence():
    data = _file_response(too_large=True, size=200 * 2**20)
    for key in ("sha256", "sha1", "md5", "content_b64"):
        data.pop(key)
    result = DownloadTool.result_from(data, max_mb=25)
    assert result.output["is_file"] is True
    assert "sha256" not in result.output
    assert "25 MB" in result.output["note"]
    assert result.files == []


@pytest.mark.parametrize(
    ("data", "note"),
    [
        (
            {"target": "https://x.example/", "is_file": False, "error": None,
             "reason": "La URL sirve una página web, no un fichero"},
            "página web",
        ),
        ({"target": "https://x.example/a.zip", "error": "HTTP 404", "status": 404}, "HTTP 404"),
    ],
)
def test_no_file(data, note):
    result = DownloadTool.result_from(data, max_mb=25)
    assert result.output["is_file"] is False
    assert note in result.output["note"]
    assert result.files == []


@pytest.fixture
def evidence_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "evidence_dir", str(tmp_path))
    return tmp_path


async def _url_asset(db) -> Asset:
    asset = Asset(type=AssetType.URL, value="https://drive.google.com/file/d/abcdefghijkl/view")
    db.add(asset)
    await db.flush()
    return asset


async def _run(db, asset, output: dict | None = None) -> ToolRun:
    run = ToolRun(
        tool_key="download",
        asset_id=asset.id,
        trigger=ToolTrigger.MANUAL,
        status=ToolRunStatus.SUCCESS,
        output=output,
        finished_at=datetime.now(UTC),
    )
    db.add(run)
    await db.flush()
    return run


async def test_store_tool_file_once(db, evidence_dir):
    asset = await _url_asset(db)
    run = await _run(db, asset)
    [file] = DownloadTool.result_from(_file_response(), max_mb=25).files

    first = await evidence_service.store_tool_file(db, asset.id, "download", run.id, file)
    again = await evidence_service.store_tool_file(db, asset.id, "download", run.id, file)
    await db.commit()

    assert first == "Guardado como evidencia"
    assert again == "Ya estaba guardado como evidencia"
    [ev] = (await db.execute(select(Evidence))).scalars().all()
    assert (ev.sha256, ev.tool_key, ev.tool_run_id, ev.filename) == (
        SHA256, "download", run.id, "factura.apk",
    )
    assert (evidence_dir / ev.storage_path).read_bytes() == CONTENT


async def test_store_tool_file_rejects_mismatched_hash(db, evidence_dir):
    asset = await _url_asset(db)
    run = await _run(db, asset)
    file = {"content_b64": base64.b64encode(b"otro").decode(), "sha256": SHA256}
    msg = await evidence_service.store_tool_file(db, asset.id, "download", run.id, file)
    assert "no coincide" in msg
    assert (await db.execute(select(Evidence))).scalars().all() == []


async def test_downloaded_hash_is_proposed_as_ioc(db):
    asset = await _url_asset(db)
    run = await _run(db, asset, {"is_file": True, "sha256": SHA256, "filename": "factura.apk"})
    await _run(db, asset, {"is_file": False, "note": "La URL sirve una página web"})
    await db.commit()

    found = [
        s for s in await ioc_suggestion_service.suggestions(db, asset)
        if s.type == IocType.HASH_SHA256
    ]
    assert [(s.value, s.source, s.tool_run_id) for s in found] == [(SHA256, "download", run.id)]
    assert "factura.apk" in found[0].context


async def test_web_url_assets_links_registered_webs(db):
    domain = Asset(type=AssetType.DOMAIN, value="phish-banco.com")
    db.add(domain)
    await db.flush()
    for host, path, url in [
        ("phish-banco.com", None, "https://phish-banco.com/"),
        ("phish-banco.com", "/kit.zip", "https://phish-banco.com/kit.zip"),
        ("login.phish-banco.com", None, "https://login.phish-banco.com/"),
    ]:
        db.add(
            WebCapture(
                asset_id=domain.id,
                host=host,
                path=path,
                captured_at=datetime.now(UTC),
                reachable=True,
                requested_url=url,
                redirect_chain=[],
            )
        )
    registered = Asset(type=AssetType.URL, value="https://phish-banco.com/kit.zip")
    db.add(registered)
    await db.commit()

    links = await asset_service.web_url_assets(db, domain)
    assert [(link.url, link.asset_id) for link in links] == [
        ("https://phish-banco.com/kit.zip", registered.id)
    ]
