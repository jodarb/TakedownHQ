"""Reputación: cada fuente con respuestas simuladas, fuentes sin clave o caídas, lo que se guarda en
el activo y las listas de bloqueo que ya no se proponen en las vías."""

import json
import uuid
from types import SimpleNamespace

import httpx
import pytest

from app.models.asset import AssetStatus, AssetType
from app.services import takedown_service
from app.tools import reputation
from app.tools.base import AssetSnapshot, ToolError

URL = "https://phish.example.net/login/"
FEED = "https://phish.example.net/login\nhttps://otra.example.org/x\nhttp://sub.malo.test/a\n"


def snapshot(asset_type: AssetType, value: str) -> AssetSnapshot:
    return AssetSnapshot(
        id=uuid.uuid4(),
        type=asset_type,
        value=value,
        status=AssetStatus.DETECTED,
        whois_created_at=None,
        registrar=None,
        subdomain_count=None,
        subdomains=None,
        dns_records=None,
    )


def make_client(routes: dict[str, httpx.Response]) -> httpx.Client:
    """Cliente que responde según el principio de la URL pedida."""

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        for prefix, response in routes.items():
            if url.startswith(prefix):
                return response
        return httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture(autouse=True)
def clean_feed_cache():
    reputation._feed_cache.update(at=0.0, urls=None)
    yield
    reputation._feed_cache.update(at=0.0, urls=None)


@pytest.fixture
def keys(monkeypatch):
    monkeypatch.setattr(reputation.app_config, "urlhaus_auth_key", "uh")
    monkeypatch.setattr(reputation.app_config, "google_safe_browsing_key", "sb")
    monkeypatch.setattr(reputation.app_config, "virustotal_api_key", "vt")
    monkeypatch.setattr(reputation.app_config, "urlscan_api_key", None)


def test_openphish_url_exacta_y_dominio():
    feed = FEED.splitlines()
    listed = reputation.check_openphish(feed, AssetType.URL, URL, "phish.example.net")
    assert listed["status"] == reputation.LISTED
    # Otra ruta del mismo host no cuenta como la URL, pero se avisa.
    other = reputation.check_openphish(
        feed, AssetType.URL, "https://phish.example.net/otra", "phish.example.net"
    )
    assert other["status"] == reputation.CLEAN
    assert "mismo host" in other["detail"]
    # En dominios cuenta cualquier URL de un subdominio.
    domain = reputation.check_openphish(feed, AssetType.DOMAIN, "malo.test", "malo.test")
    assert domain["status"] == reputation.LISTED
    assert domain["urls"] == ["http://sub.malo.test/a"]
    # Un dominio que solo contiene el nombre al final no es un subdominio.
    assert (
        reputation.check_openphish(feed, AssetType.DOMAIN, "lo.test", "lo.test")["status"]
        == reputation.CLEAN
    )


def test_feed_en_cache():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, text=FEED)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        reputation.openphish_feed(client, 6)
        reputation.openphish_feed(client, 6)
    assert len(calls) == 1


def test_todas_las_fuentes(keys):
    vt_url = {
        "data": {
            "attributes": {
                "last_analysis_stats": {"malicious": 2, "harmless": 60, "undetected": 8},
                "last_analysis_results": {
                    "Netcraft": {"category": "malicious", "result": "phishing"},
                    "Google Safebrowsing": {"category": "phishing", "result": "phishing"},
                    "Otro": {"category": "harmless", "result": "clean"},
                },
                "first_submission_date": 1_700_000_000,
            }
        }
    }
    routes = {
        reputation.OPENPHISH_FEED: httpx.Response(200, text=FEED),
        f"{reputation.URLHAUS_API}/url/": httpx.Response(
            200,
            json={
                "query_status": "ok",
                "threat": "malware_download",
                "url_status": "online",
                "date_added": "2024-05-01 10:20:30 UTC",
                "urlhaus_reference": "https://urlhaus.abuse.ch/url/1/",
            },
        ),
        reputation.SAFE_BROWSING_API: httpx.Response(
            200, json={"matches": [{"threatType": "SOCIAL_ENGINEERING"}]}
        ),
        f"{reputation.VIRUSTOTAL_API}/urls/": httpx.Response(200, json=vt_url),
        f"{reputation.VIRUSTOTAL_API}/domains/": httpx.Response(404),
        reputation.URLSCAN_API: httpx.Response(200, json={"total": 0, "results": []}),
    }
    with make_client(routes) as client:
        sources = reputation.check_all(
            client, AssetType.URL, URL, "phish.example.net", {"openphish_cache_hours": 6}
        )
    by_key = {s["key"]: s for s in sources}
    assert by_key["openphish"]["status"] == reputation.LISTED
    assert by_key["urlhaus"]["since"] == "2024-05-01T10:20:30Z"
    assert by_key["urlhaus"]["verdict"] == "malware download"
    assert "phishing" in by_key["safebrowsing"]["verdict"]
    assert [e["engine"] for e in by_key["virustotal"]["engines"]] == [
        "Google Safebrowsing",
        "Netcraft",
    ]
    assert by_key["urlscan"]["status"] == reputation.CLEAN
    assert all(s["summary"] for s in sources)
    found = reputation.listings(sources)
    assert {f["source"] for f in found} == {"openphish", "urlhaus", "safebrowsing", "virustotal"}
    assert reputation.listed_names(found)[-2:] == ["Google Safebrowsing", "Netcraft"]


def test_sin_claves_y_fuente_caida(monkeypatch):
    for key in ("urlhaus_auth_key", "google_safe_browsing_key", "virustotal_api_key"):
        monkeypatch.setattr(reputation.app_config, key, None)
    routes = {
        reputation.OPENPHISH_FEED: httpx.Response(503),
        reputation.URLSCAN_API: httpx.Response(200, json={"total": 0, "results": []}),
    }
    with make_client(routes) as client:
        sources = reputation.check_all(client, AssetType.DOMAIN, "ok.test", "ok.test", {})
    by_key = {s["key"]: s for s in sources}
    assert by_key["openphish"]["status"] == reputation.ERROR
    assert by_key["virustotal"]["status"] == reputation.DISABLED
    assert "VIRUSTOTAL_API_KEY" in by_key["virustotal"]["detail"]
    assert by_key["urlscan"]["status"] == reputation.CLEAN


def test_falla_si_no_se_consulta_ninguna(monkeypatch):
    def broken(*args, **kwargs):
        return [reputation._source("openphish", reputation.ERROR, detail="caído")]

    monkeypatch.setattr(reputation, "check_all", broken)
    with pytest.raises(ToolError):
        reputation.ReputationTool().run(snapshot(AssetType.DOMAIN, "a.test"), {}, {})


def test_virustotal_limite(keys):
    routes = {f"{reputation.VIRUSTOTAL_API}/": httpx.Response(429)}
    with make_client(routes) as client:
        result = reputation.check_virustotal(client, "vt", AssetType.DOMAIN, "a.test", "a.test")
    assert result["status"] == reputation.ERROR
    assert "4 consultas" in result["detail"]


def test_urlscan_solo_dice_el_primero_si_vienen_todos():
    results = [{"task": {"time": f"2026-12-{d:02d}T10:00:00.000Z"}} for d in (20, 10)]
    for total, expected in (
        (2, "el primero el 2026-12-10"),
        (500, "el más reciente el 2026-12-20"),
    ):
        routes = {
            reputation.URLSCAN_API: httpx.Response(200, json={"total": total, "results": results})
        }
        with make_client(routes) as client:
            out = reputation.check_urlscan(client, None, AssetType.DOMAIN, "a.test", "a.test")
        assert expected in out["detail"]


def _provider(name: str):
    return SimpleNamespace(
        id=uuid.uuid4(),
        name=name,
        kinds=["blocklist"],
        asset_types=[],
        channels=[{"kind": "form", "value": f"https://{name.lower()}.test/report", "label": ""}],
        match_rules={},
        notes=None,
        active=True,
    )


def test_listas_de_bloqueo_ya_incluidas():
    catalog = takedown_service.Catalog(
        [
            _provider("Google Safe Browsing"),
            _provider("Netcraft"),
            _provider("Microsoft SmartScreen"),
        ]
    )
    reputation_data = [
        {"source": "virustotal", "name": "VirusTotal", "engines": ["Netcraft"], "since": None},
        {
            "source": "safebrowsing",
            "name": "Google Safe Browsing",
            "since": "2026-12-01T00:00:00Z",
        },
    ]
    [route] = takedown_service._blocklist_route(catalog, AssetType.URL, reputation_data)
    labels = [c.label for c in route.channels]
    assert labels == ["Microsoft SmartScreen"]
    assert any("Netcraft: ya incluido (según VirusTotal)" in n for n in route.notes)
    assert any("Google Safe Browsing: ya incluido desde el 2026-12-01" in n for n in route.notes)
    assert "reputation" in route.found_by
    # Si ya está en todas, no hay vía de listas de bloqueo.
    everything = [*reputation_data, {"name": "Microsoft SmartScreen"}]
    assert takedown_service._blocklist_route(catalog, AssetType.URL, everything) == []
    # Sin reputación, todas.
    [route] = takedown_service._blocklist_route(catalog, AssetType.URL, None)
    assert len(route.channels) == 3


def test_salida_serializable(keys, monkeypatch):
    monkeypatch.setattr(
        reputation,
        "check_all",
        lambda *a, **k: [reputation._source("openphish", reputation.CLEAN, summary="x")],
    )
    result = reputation.ReputationTool().run(snapshot(AssetType.URL, URL), {}, {})
    assert result.changes == {"reputation": []}
    json.dumps(result.output)
