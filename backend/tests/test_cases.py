"""Casos de takedown (etapa 1a): un caso por activo, solicitudes con su cronología, sugerencia de
«Solicitado», permisos, visibilidad por cliente y lista de casos."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient

from app.core import security
from app.core.database import get_db
from app.main import app
from app.models.asset import Asset, AssetStatus, AssetType
from app.models.client import Client
from app.models.evidence import Evidence
from app.models.provider import Provider
from app.models.user import User, UserClient, UserRole
from app.services import tool_service

PASSWORD = "contraseña-de-prueba"


@pytest.fixture(autouse=True)
def no_queue(monkeypatch):
    monkeypatch.setattr(tool_service.celery_app, "send_task", lambda *a, **kw: None)


@pytest.fixture
async def api(db) -> AsyncIterator[None]:
    async def override() -> AsyncIterator:
        yield db

    app.dependency_overrides[get_db] = override
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_db, None)


@asynccontextmanager
async def login(username: str) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="https://test") as c:
        res = await c.post("/api/v1/auth/login", json={"username": username, "password": PASSWORD})
        assert res.status_code == 200, res.text
        yield c


def user(username: str, role: UserRole, **kw) -> User:
    return User(
        username=username,
        role=role.value,
        password_hash=security.hash_password(PASSWORD),
        must_change_password=False,
        **kw,
    )


@pytest.fixture
async def world(db):
    a, b = Client(name="A"), Client(name="B")
    db.add_all([a, b])
    await db.flush()
    asset = Asset(type=AssetType.DOMAIN, value="phish-a.example", client_id=a.id)
    other = Asset(type=AssetType.DOMAIN, value="phish-b.example", client_id=b.id)
    provider = Provider(name="Registrador Ejemplo", kinds=["registrar"])
    db.add_all([asset, other, provider])
    await db.flush()
    evidence = Evidence(
        asset_id=asset.id,
        title="captura",
        filename="c.png",
        content_type="image/png",
        size=1,
        sha256="0" * 64,
        storage_path="x",
    )
    foreign_evidence = Evidence(
        asset_id=other.id,
        title="otra",
        filename="o.png",
        content_type="image/png",
        size=1,
        sha256="1" * 64,
        storage_path="y",
    )
    analyst = user("ana", UserRole.ANALYST, all_clients=False)
    reader = user("lector", UserRole.READER)
    db.add_all([evidence, foreign_evidence, analyst, reader])
    await db.flush()
    db.add(UserClient(user_id=analyst.id, client_id=a.id))
    await db.commit()
    return {
        "asset": asset.id,
        "other": other.id,
        "provider": provider.id,
        "evidence": evidence.id,
        "foreign_evidence": foreign_evidence.id,
    }


def request_body(world, **kw) -> dict:
    return {
        "provider_id": str(world["provider"]),
        "route_kind": "registrar",
        "provider_name": "Registrador Ejemplo",
        "route_reason": "Registro malicioso: primero el registrador",
        "channel_kind": "email",
        "channel_value": "abuse@registrador.example",
        "subject": "Phishing en phish-a.example",
        "body": "Hola,\n\nOs pedimos la retirada…",
        **kw,
    }


async def test_sin_caso_y_alta_de_la_primera_solicitud_lo_abre(api, world):
    base = f"/api/v1/assets/{world['asset']}/case"
    async with login("ana") as c:
        res = await c.get(base)
        assert res.status_code == 200 and res.json() is None

        res = await c.post(f"{base}/requests", json=request_body(world))
        assert res.status_code == 201, res.text
        case = res.json()
        assert case["status"] == "open"
        [req] = case["requests"]
        assert req["status"] == "draft" and req["sent_at"] is None
        assert req["provider_id"] == str(world["provider"])
        assert [e["kind"] for e in req["events"]] == ["created"]
        # Un borrador no sugiere «Solicitado».
        assert case["status_suggestion"] is None

        # Abrir otro caso: no, uno por activo.
        res = await c.post(base, json={})
        assert res.status_code == 409


async def test_enviar_sugiere_solicitado_y_queda_en_la_cronologia(api, world):
    base = f"/api/v1/assets/{world['asset']}/case"
    async with login("ana") as c:
        case = (await c.post(f"{base}/requests", json=request_body(world))).json()
        req_id = case["requests"][0]["id"]
        res = await c.patch(
            f"{base}/requests/{req_id}",
            json={"status": "sent", "reference": "TICKET-42", "note": "Enviado por correo"},
        )
        assert res.status_code == 200, res.text
        case = res.json()
        req = case["requests"][0]
        assert req["status"] == "sent" and req["sent_at"] is not None
        assert req["reference"] == "TICKET-42"
        status_event = req["events"][0]
        assert status_event["kind"] == "status"
        assert (status_event["from_status"], status_event["to_status"]) == ("draft", "sent")
        assert status_event["note"] == "Enviado por correo"
        assert case["status_suggestion"] == "requested"

        # Respuesta del proveedor, fechada ayer.
        yesterday = (datetime.now(UTC) - timedelta(days=1)).isoformat()
        res = await c.post(
            f"{base}/requests/{req_id}/events",
            json={"kind": "reply", "note": "Lo están revisando", "occurred_at": yesterday},
        )
        assert res.status_code == 201
        kinds = [e["kind"] for e in res.json()["requests"][0]["events"]]
        assert sorted(kinds) == ["created", "reply", "status"]

        # Una vez el activo está «Solicitado», ya no se sugiere.
        res = await c.post(f"/api/v1/assets/{world['asset']}/status", json={"status": "requested"})
        assert res.status_code == 200
        assert (await c.get(base)).json()["status_suggestion"] is None


async def test_las_solicitudes_anteriores_al_ultimo_cambio_de_estado_no_cuentan(api, db, world):
    base = f"/api/v1/assets/{world['asset']}/case"
    async with login("ana") as c:
        old = (datetime.now(UTC) - timedelta(days=10)).isoformat()
        res = await c.post(f"{base}/requests", json=request_body(world, status="sent", sent_at=old))
        assert res.status_code == 201
        # Retirado y luego reactivado: la solicitud de hace 10 días no sugiere nada.
        for s in ("taken_down", "reactivated"):
            await c.post(f"/api/v1/assets/{world['asset']}/status", json={"status": s})
        assert (await c.get(base)).json()["status_suggestion"] is None
        # Una nueva, enviada ahora, sí.
        res = await c.post(f"{base}/requests", json=request_body(world, status="sent"))
        assert res.json()["status_suggestion"] == AssetStatus.REQUESTED.value


async def test_cerrar_reabrir_y_solicitudes_en_caso_cerrado(api, world):
    base = f"/api/v1/assets/{world['asset']}/case"
    async with login("ana") as c:
        assert (await c.post(base, json={"notes": "Campaña X"})).status_code == 201
        res = await c.patch(base, json={"status": "closed", "close_reason": "Retirado"})
        case = res.json()
        assert case["status"] == "closed" and case["closed_at"] is not None
        assert case["close_reason"] == "Retirado" and case["notes"] == "Campaña X"

        res = await c.post(f"{base}/requests", json=request_body(world))
        assert res.status_code == 409 and "reábrelo" in res.json()["detail"]
        assert (await c.post(base, json={})).status_code == 409

        case = (await c.patch(base, json={"status": "open"})).json()
        assert case["status"] == "open" and case["closed_at"] is None
        assert case["close_reason"] is None


async def test_referencias_validadas(api, world):
    base = f"/api/v1/assets/{world['asset']}/case/requests"
    async with login("ana") as c:
        res = await c.post(
            base, json=request_body(world, evidence_ids=[str(world["foreign_evidence"])])
        )
        assert res.status_code == 422 and "evidencia" in res.json()["detail"]
        res = await c.post(base, json=request_body(world, provider_id=str(world["asset"])))
        assert res.status_code == 422 and "proveedor" in res.json()["detail"]
        res = await c.post(base, json=request_body(world, channel_value="   "))
        assert res.status_code == 422
        res = await c.post(base, json=request_body(world, status="resolved"))
        assert res.status_code == 422  # Se crea como borrador o enviada.

        res = await c.post(base, json=request_body(world, evidence_ids=[str(world["evidence"])]))
        assert res.status_code == 201
        assert res.json()["requests"][0]["evidence_ids"] == [str(world["evidence"])]


async def test_solo_se_borran_borradores(api, world):
    base = f"/api/v1/assets/{world['asset']}/case/requests"
    async with login("ana") as c:
        draft = (await c.post(base, json=request_body(world))).json()["requests"][0]["id"]
        sent = (await c.post(base, json=request_body(world, status="sent"))).json()
        sent_id = next(r["id"] for r in sent["requests"] if r["status"] == "sent")
        assert (await c.delete(f"{base}/{sent_id}")).status_code == 409
        assert (await c.delete(f"{base}/{draft}")).status_code == 204
        assert (await c.delete(f"{base}/{draft}")).status_code == 404


async def test_permisos_y_visibilidad(api, world):
    async with login("lector") as c:
        res = await c.post(
            f"/api/v1/assets/{world['asset']}/case/requests", json=request_body(world)
        )
        assert res.status_code == 403
        assert (await c.get(f"/api/v1/assets/{world['asset']}/case")).status_code == 200
    async with login("ana") as c:
        # Activo de un cliente que no ve: 404, como si no existiera.
        res = await c.post(
            f"/api/v1/assets/{world['other']}/case/requests", json=request_body(world)
        )
        assert res.status_code == 404


async def test_lista_de_casos(api, world):
    async with login("lector") as c:
        assert (await c.get("/api/v1/cases")).json() == {"items": [], "total": 0}
    async with login("lector") as reader, login("ana") as ana:
        await ana.post(
            f"/api/v1/assets/{world['asset']}/case/requests",
            json=request_body(world, status="sent", reference="TICKET-9"),
        )
        # El lector lo ve todo (all_clients por defecto); Ana, solo su cliente.
        page = (await reader.get("/api/v1/cases")).json()
        assert page["total"] == 1
        [item] = page["items"]
        assert item["asset"]["value"] == "phish-a.example"
        assert item["asset"]["client"]["name"] == "A"
        assert item["requests_total"] == 1 and item["requests_by_status"] == {"sent": 1}
        assert item["providers"] == ["Registrador Ejemplo"]

        for query, expected in [
            ("status=open", 1),
            ("status=closed", 0),
            ("request_status=sent", 1),
            ("request_status=resolved", 0),
            (f"provider_id={world['provider']}", 1),
            ("q=ticket-9", 1),
            ("q=registrador", 1),
            ("q=phish-a", 1),
            ("q=%25", 0),  # «%» se busca literal, no como comodín.
        ]:
            res = await reader.get(f"/api/v1/cases?{query}")
            assert res.json()["total"] == expected, query


async def test_leer_correo_enviado(api, world):
    eml = (
        b"From: ana@example.org\r\nTo: abuse@registrador.example\r\n"
        b"Subject: Phishing en phish-a.example\r\nDate: Wed, 09 Dec 2026 10:15:00 +0000\r\n"
        b"\r\nHola,\r\nOs pedimos la retirada.\r\n"
    )
    url = f"/api/v1/assets/{world['asset']}/case/parse-email"
    async with login("ana") as c:
        res = await c.post(url, files={"file": ("enviado.eml", eml, "message/rfc822")})
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["to"] == ["abuse@registrador.example"]
        assert data["subject"] == "Phishing en phish-a.example"
        assert data["date"].startswith("2026-12-09T10:15:00")
        assert data["body"] == "Hola,\nOs pedimos la retirada."
        bad = await c.post(url, files={"file": ("x.eml", b"nada", "message/rfc822")})
        assert bad.status_code == 422
        # Ni lo guarda ni abre el caso.
        assert (await c.get(f"/api/v1/assets/{world['asset']}/case")).json() is None
        other = f"/api/v1/assets/{world['other']}/case/parse-email"
        res = await c.post(other, files={"file": ("enviado.eml", eml, "message/rfc822")})
        assert res.status_code == 404
    async with login("lector") as c:
        res = await c.post(url, files={"file": ("enviado.eml", eml, "message/rfc822")})
        assert res.status_code == 403
