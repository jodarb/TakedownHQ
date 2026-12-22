"""Expansión de acortadores (sin red) y Wayback Machine (respuestas de archive.org simuladas)."""

import uuid

import httpx
import pytest

from app.models.asset import AssetStatus, AssetType
from app.tools import wayback
from app.tools.base import AssetSnapshot, ToolError
from app.tools.shortener import ShortenerTool, shortener_of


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


def test_acortador_de_la_lista():
    shorteners = ["bit.ly", "# comentario", "*.cutt.ly", "T.CO"]
    assert shortener_of("bit.ly", shorteners) == "bit.ly"
    assert shortener_of("www.cutt.ly", shorteners) == "cutt.ly"
    assert shortener_of("t.co", shorteners) == "t.co"
    assert shortener_of("notbit.ly", shorteners) is None


def test_destino_desde_la_captura():
    capture = {
        "final_url": "https://destino.example/login",
        "reachable": True,
        "redirect_chain": [
            {"url": "https://bit.ly/x", "status": 301},
            {"url": "https://destino.example/login", "status": 200},
        ],
        "captured_at": "2026-12-22T10:00:00Z",
    }
    out = (
        ShortenerTool()
        .run(
            snapshot(AssetType.URL, "https://bit.ly/x"),
            {},
            {"paths": ["bit.ly"], "capture": capture},
        )
        .output
    )
    assert out["destination"] == "https://destino.example/login"
    assert out["destination_host"] == "destino.example"
    assert out["hops"] == ["301 · https://bit.ly/x", "200 · https://destino.example/login"]


def test_acortador_sin_captura_o_sin_redireccion():
    tool = ShortenerTool()
    asset = snapshot(AssetType.URL, "https://bit.ly/x")
    out = tool.run(asset, {}, {"paths": ["bit.ly"], "capture": None}).output
    assert out["needs_capture"] is True
    same = {"final_url": "https://bit.ly/x/", "reachable": True, "redirect_chain": []}
    out = tool.run(asset, {}, {"paths": ["bit.ly"], "capture": same}).output
    assert "destination" not in out
    # Un host que no es acortador no mira la captura.
    out = tool.run(snapshot(AssetType.URL, "https://a.test/"), {}, {"paths": ["bit.ly"]}).output
    assert out == {"host": "a.test", "is_shortener": False, "note": out["note"]}


def test_wayback_time():
    assert wayback.wayback_time("20240501102030") == "2024-05-01T10:20:30Z"
    assert wayback.wayback_time("20240501") == "2024-05-01T00:00:00Z"
    assert wayback.wayback_time("x") is None


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_cdx_primera_y_ultima():
    def handler(request):
        limit = request.url.params["limit"]
        ts = "20200101000000" if limit == "1" else "20261201000000"
        rows = [["timestamp", "original", "statuscode"], [ts, "http://a.test/", "200"]]
        return httpx.Response(200, json=rows)

    with _client(handler) as client:
        first = wayback.cdx_edge(client, "a.test", last=False)
        last = wayback.cdx_edge(client, "a.test", last=True)
    assert first == {
        "at": "2020-01-01T00:00:00Z",
        "url": "https://web.archive.org/web/20200101000000/http://a.test/",
        "status": 200,
    }
    assert last["at"].startswith("2026-12-01")


def test_cdx_sin_capturas():
    with _client(lambda r: httpx.Response(200, text="")) as client:
        assert wayback.cdx_edge(client, "a.test", last=False) is None


def test_save_page_anonimo_con_reintento(monkeypatch):
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(429)
        return httpx.Response(
            200, headers={"content-location": "/web/20261222120000/https://a.test/"}
        )

    monkeypatch.setattr(wayback.time, "sleep", lambda s: None)
    with _client(handler) as client:
        saved = wayback.save_page(client, "https://a.test/")
    assert saved == {
        "archived_url": "https://web.archive.org/web/20261222120000/https://a.test/",
        "archived_at": "2026-12-22T12:00:00Z",
    }
    assert len(calls) == 2


def test_save_page_se_rinde(monkeypatch):
    monkeypatch.setattr(wayback.time, "sleep", lambda s: None)
    with _client(lambda r: httpx.Response(503)) as client, pytest.raises(ToolError) as e:
        wayback.save_page(client, "https://a.test/")
    assert "3 intentos" in str(e.value)


def test_spn2_con_claves(monkeypatch):
    monkeypatch.setattr(wayback.time, "sleep", lambda s: None)

    def handler(request):
        assert request.headers["authorization"] == "LOW k:s"
        if request.method == "POST":
            return httpx.Response(200, json={"job_id": "j1"})
        return httpx.Response(
            200,
            json={
                "status": "success",
                "timestamp": "20261222130000",
                "original_url": "https://a.test/",
            },
        )

    with _client(handler) as client:
        saved = wayback.save_page(client, "https://a.test/", {"access": "k", "secret": "s"})
    assert saved["archived_url"] == "https://web.archive.org/web/20261222130000/https://a.test/"


def test_wayback_guarda_aunque_spn_responda_error(monkeypatch):
    """Si «Save Page Now» da error pero CDX ya tiene una copia de esta ejecución, cuenta."""
    monkeypatch.setattr(
        wayback,
        "save_page",
        lambda client, url, keys=None: (_ for _ in ()).throw(ToolError("archive.org 523")),
    )
    now = wayback.datetime.now(wayback.UTC).strftime("%Y%m%d%H%M%S")

    def edge(client, url, *, last, ok_only=False):
        ts = now if last else "20200101000000"
        return {"at": wayback.wayback_time(ts), "url": wayback.archived_link(ts, url), "status": 200}

    monkeypatch.setattr(wayback, "cdx_edge", edge)
    out = (
        wayback.WaybackTool()
        .run(snapshot(AssetType.URL, "https://a.test/x"), {"save_page": 1}, {})
        .output
    )
    assert out["saved"] is True
    assert out["archived_status"] == 200
    assert out["archived_url"].endswith("/https://a.test/x")
    assert "save_error" not in out
    assert out["host_first_archived"] == "2020-01-01T00:00:00Z"


def test_wayback_dominio_solo_fechas(monkeypatch):
    seen = []

    def edge(client, url, *, last, ok_only=False):
        seen.append(url)
        return None

    monkeypatch.setattr(wayback, "cdx_edge", edge)
    out = (
        wayback.WaybackTool().run(snapshot(AssetType.DOMAIN, "a.test"), {"save_page": 0}, {}).output
    )
    assert seen == ["a.test", "a.test"]  # copias 2xx y, al no haber, cualquiera
    assert out == {"target": "https://a.test/", "first_archived": "Nunca archivada"}


SORRY_PAGE = """<html><body><div class="row"><div>
<h2>Sorry</h2>
<p>Cannot resolve host no-existe.test. If the site is online, it may be blocking access from our
service.</p></div></div></body></html>"""


def test_save_page_motivo_de_archive_sin_reintentar(monkeypatch):
    """Con la página de error de «Save Page Now», el motivo es definitivo: no se reintenta."""
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(523, text=SORRY_PAGE, headers={"content-type": "text/html"})

    monkeypatch.setattr(wayback.time, "sleep", lambda s: None)
    with _client(handler) as client, pytest.raises(ToolError) as e:
        wayback.save_page(client, "https://no-existe.test/")
    assert len(calls) == 1
    msg = str(e.value)
    assert msg.startswith("No se pudo guardar: el dominio no resuelve desde archive.org")
    assert "HTTP 523" in msg and "Cannot resolve host no-existe.test" in msg


def test_spn2_error_con_motivo(monkeypatch):
    monkeypatch.setattr(wayback.time, "sleep", lambda s: None)

    def handler(request):
        if request.method == "POST":
            return httpx.Response(200, json={"job_id": "j1"})
        return httpx.Response(
            200, json={"status": "error", "status_ext": "error:blocked", "message": "Blocked."}
        )

    with _client(handler) as client, pytest.raises(ToolError) as e:
        wayback.save_page(client, "https://a.test/", {"access": "k", "secret": "s"})
    assert "la web bloquea a archive.org" in str(e.value)
    assert "error:blocked" in str(e.value)


def test_reason():
    assert wayback.reason("error:invalid-ssl-cert") == "el certificado TLS de la web no es válido"
    assert wayback.reason("Algo raro") == "Algo raro"


def test_cdx_solo_copias_validas():
    """Solo cuentan las copias guardadas con 2xx; si no hay, se dice qué guardó archive.org."""
    seen = []

    def handler(request):
        seen.append(request.url.params.get("filter"))
        if request.url.params.get("filter") == wayback.OK_FILTER:
            return httpx.Response(200, json=[])
        rows = [["timestamp", "original", "statuscode"], ["20261010155938", "http://a.test/", "404"]]
        return httpx.Response(200, json=rows)

    with _client(handler) as client:
        assert wayback.cdx_edge(client, "a.test", last=False, ok_only=True) is None
        bad = wayback.cdx_edge(client, "a.test", last=True)
    assert bad["status"] == 404
    assert seen == [wayback.OK_FILTER, None]


def test_wayback_sin_copias_validas(monkeypatch):
    def edge(client, url, *, last, ok_only=False):
        if ok_only:
            return None
        return {"at": "2026-10-10T15:59:38Z", "url": "https://web.archive.org/web/x", "status": 404}

    monkeypatch.setattr(wayback, "cdx_edge", edge)
    out = wayback.WaybackTool().run(snapshot(AssetType.DOMAIN, "a.test"), {"save_page": 0}, {})
    assert out.output["first_archived"] == (
        "Sin copias válidas: la última (2026-10-10) guardó un error (HTTP 404)"
    )


def test_copia_guardada_con_error(monkeypatch):
    """«Save Page Now» guarda, pero la web respondió 404: la copia muestra el error."""

    def handler(request):
        rows = [["timestamp", "statuscode"], ["20261222120000", "404"]]
        return httpx.Response(200, json=rows)

    out = {"archived_url": "https://web.archive.org/web/20261222120000/https://a.test/"}
    with _client(handler) as client:
        wayback._check_saved_status(client, "https://a.test/", out)
    assert out["archived_status"] == 404
    assert "HTTP 404" in out["save_note"]
