"""URLs cuyo host es una IP: «¿Sigue en línea?» decide solo por la web (resolver «8.8.8.8» como
nombre da NXDOMAIN y RDAP no aplica) y el runner guarda sus capturas también con IPv6."""

import uuid

import pytest

from app.models.asset import AssetStatus, AssetType, Liveness
from app.tools import AssetSnapshot, liveness
from app.workers import tool_runner

TOOL = liveness.LivenessTool()


@pytest.fixture(autouse=True)
def no_dns_ni_rdap(monkeypatch):
    """Con una IP no se consulta DNS ni RDAP: si se llamaran, el test falla."""

    def boom(host):
        raise AssertionError(f"No debería consultarse DNS/RDAP para {host}")

    monkeypatch.setattr(liveness, "_dns", boom)
    monkeypatch.setattr(liveness, "_rdap_status", boom)


def http(monkeypatch, response: dict) -> list[str]:
    seen: list[str] = []

    def fake(target, egress, agents=None):
        seen.append(target)
        return response

    monkeypatch.setattr(liveness, "_http", fake)
    return seen


def url(value: str, status: AssetStatus = AssetStatus.REQUESTED) -> AssetSnapshot:
    return AssetSnapshot(
        id=uuid.uuid4(),
        type=AssetType.URL,
        value=value,
        status=status,
        whois_created_at=None,
        registrar=None,
        subdomain_count=None,
        subdomains=None,
        dns_records=None,
    )


@pytest.mark.parametrize("value", ["http://8.8.8.8/login", "http://[2001:db8::1]/login"])
def test_ip_en_linea_si_la_web_responde(monkeypatch, value):
    seen = http(monkeypatch, {"reachable": True, "status": 200, "final_url": value})
    result = TOOL.run(url(value), {}, {})
    assert seen == [value]
    assert result.changes["liveness_state"] == Liveness.ONLINE.value
    assert result.output["dns"] == "ip"
    assert result.status_change is None


def test_ip_fuera_de_linea_solo_si_la_web_no_responde(monkeypatch):
    http(monkeypatch, {"reachable": False})
    result = TOOL.run(url("http://8.8.8.8/login"), {}, {})
    assert result.changes["liveness_state"] == Liveness.OFFLINE.value
    assert result.changes["liveness_reason"] == "La web no responde"
    assert "NXDOMAIN" not in result.changes["liveness_reason"]


def test_ipv6_sin_respuesta_no_se_da_por_caida(monkeypatch):
    """La red de captura no tiene IPv6: sin respuesta, no se sabe si está caída."""
    http(monkeypatch, {"reachable": False})
    result = TOOL.run(url("http://[2001:db8::1]/login"), {}, {})
    assert result.changes["liveness_state"] == Liveness.UNKNOWN.value
    assert "IPv6" in result.changes["liveness_reason"]
    # Para las reglas del ciclo de vida no es «sin respuesta»: no se observó la web.
    assert liveness.signals(result.output)["http_class"] is None


def test_ipv6_que_responde_con_error_si_esta_fuera_de_linea(monkeypatch):
    http(monkeypatch, {"reachable": True, "status": 404, "final_url": "http://[2001:db8::1]/x"})
    result = TOOL.run(url("http://[2001:db8::1]/x"), {}, {})
    assert result.changes["liveness_state"] == Liveness.OFFLINE.value


def test_ip_sin_lanzador_no_se_pudo_comprobar(monkeypatch):
    http(monkeypatch, {"launcher_error": "Lanzador no disponible: timeout"})
    result = TOOL.run(url("http://8.8.8.8/login"), {}, {})
    assert result.changes["liveness_state"] == Liveness.UNKNOWN.value
    assert liveness.signals(result.output)["liveness"] == Liveness.UNKNOWN.value
    assert liveness.signals(result.output)["http_class"] is None


@pytest.mark.parametrize(
    ("host", "ok"),
    [
        ("ejemplo.com", True),
        ("8.8.8.8", True),
        ("2001:db8::1", True),
        ("../etc", False),
        ("a/b", False),
        ("", False),
    ],
)
def test_host_valido_para_guardar_capturas(host, ok):
    assert tool_runner._safe_capture_host(host) is ok
