"""Casos de takedown: cada caso es una petición a una vía, con su cronología y sus evidencias;
varios por activo, sugerencia de «Solicitado», permisos, visibilidad por cliente y lista."""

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


def case_body(world, **kw) -> dict:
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


def cases_url(world, key="asset") -> str:
    return f"/api/v1/assets/{world[key]}/cases"


async def upload(c: AsyncClient, world, title="captura nueva", case_id=None, key="asset") -> dict:
    data = {"title": title}
    if case_id:
        data["case_id"] = case_id
    res = await c.post(
        f"/api/v1/assets/{world[key]}/evidence",
        data=data,
        files={"file": (f"{title}.txt", title.encode(), "text/plain")},
    )
    assert res.status_code == 201, res.text
    return res.json()


@pytest.fixture(autouse=True)
def evidence_dir(tmp_path, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "evidence_dir", str(tmp_path))


async def test_abrir_caso_como_borrador_y_enviarlo(api, world):
    url = cases_url(world)
    async with login("ana") as c:
        assert (await c.get(url)).json() == []
        res = await c.post(url, json=case_body(world))
        assert res.status_code == 201, res.text
        case = res.json()
        assert case["number"] == 1 and case["status"] == "pending"
        assert case["sent_at"] is None
        assert case["provider_id"] == str(world["provider"])
        assert case["channel_value"] == "abuse@registrador.example"
        assert [e["kind"] for e in case["events"]] == ["created"]
        # Un borrador no sugiere «Solicitado».
        assert case["status_suggestion"] is None

        res = await c.patch(
            f"{url}/{case['id']}",
            json={"status": "sent", "reference": "TICKET-42", "note": "Enviado"},
        )
        assert res.status_code == 200, res.text
        case = res.json()
        assert case["status"] == "sent" and case["sent_at"] is not None
        assert case["reference"] == "TICKET-42"
        event = case["events"][0]
        assert event["kind"] == "status" and event["note"] == "Enviado"
        assert (event["from_status"], event["to_status"]) == ("pending", "sent")
        assert case["status_suggestion"] == "requested"

        # Respuesta del proveedor, fechada ayer.
        yesterday = (datetime.now(UTC) - timedelta(days=1)).isoformat()
        res = await c.post(
            f"{url}/{case['id']}/events",
            json={"kind": "reply", "note": "Lo están revisando", "occurred_at": yesterday},
        )
        assert res.status_code == 201
        assert sorted(e["kind"] for e in res.json()["events"]) == ["created", "reply", "status"]

        # Una vez el activo está «Solicitado», ya no se sugiere.
        res = await c.post(f"/api/v1/assets/{world['asset']}/status", json={"status": "requested"})
        assert res.status_code == 200
        assert (await c.get(url)).json()[0]["status_suggestion"] is None


async def test_varios_casos_abiertos_a_la_vez(api, db, world):
    url = cases_url(world)
    # Otro activo del mismo cliente (Ana lo ve): sus rutas no sirven para los casos del primero.
    first_asset = await db.get(Asset, world["asset"])
    sibling = Asset(type=AssetType.DOMAIN, value="phish-c.example", client_id=first_asset.client_id)
    db.add(sibling)
    await db.commit()
    sibling_url = cases_url({"asset": sibling.id})
    async with login("lector") as reader, login("ana") as c:
        registrar = (await c.post(url, json=case_body(world, status="sent"))).json()
        hosting = (
            await c.post(
                url,
                json=case_body(
                    world,
                    provider_id=None,
                    route_kind="hosting",
                    provider_name="Hosting Ejemplo",
                    channel_value="abuse@hosting.example",
                ),
            )
        ).json()
        assert (registrar["number"], hosting["number"]) == (1, 2)
        await c.patch(f"{url}/{registrar['id']}", json={"status": "succeeded"})
        third = (await c.post(url, json=case_body(world))).json()
        assert third["number"] == 3

        listed = (await c.get(url)).json()
        # Abiertos primero y, dentro, del más reciente al más antiguo.
        assert [(x["number"], x["status"]) for x in listed] == [
            (3, "pending"),
            (2, "pending"),
            (1, "succeeded"),
        ]

        # Un caso se busca dentro de su activo.
        res = await c.patch(f"{sibling_url}/{hosting['id']}", json={"reference": "X"})
        assert res.status_code == 404

        page = (await reader.get("/api/v1/cases")).json()
        assert page["total"] == 3
        item = next(i for i in page["items"] if i["number"] == 2)
        assert item["provider_name"] == "Hosting Ejemplo"
        assert item["status"] == "pending"


async def test_las_solicitudes_anteriores_al_ultimo_cambio_de_estado_no_cuentan(api, world):
    url = cases_url(world)
    async with login("ana") as c:
        old = (datetime.now(UTC) - timedelta(days=10)).isoformat()
        res = await c.post(url, json=case_body(world, status="sent", sent_at=old))
        assert res.status_code == 201
        # Retirado y luego reactivado: el envío de hace 10 días no sugiere nada.
        for s in ("taken_down", "reactivated"):
            await c.post(f"/api/v1/assets/{world['asset']}/status", json={"status": s})
        assert (await c.get(url)).json()[0]["status_suggestion"] is None
        # Un caso nuevo, enviado ahora, sí.
        res = await c.post(url, json=case_body(world, status="sent"))
        assert res.json()["status_suggestion"] == AssetStatus.REQUESTED.value


async def test_resolver_y_volver_a_abrir(api, world):
    url = cases_url(world)
    async with login("ana") as c:
        case = (await c.post(url, json=case_body(world, notes="Campaña X"))).json()
        res = await c.patch(
            f"{url}/{case['id']}", json={"status": "succeeded", "note": "Retirado"}
        )
        case = res.json()
        assert case["status"] == "succeeded" and case["closed_at"] is not None
        # Resolver uno pendiente lo da por enviado.
        assert case["sent_at"] is not None and case["notes"] == "Campaña X"
        assert case["events"][0]["note"] == "Retirado"
        assert case["status_suggestion"] is None
        case = (await c.patch(f"{url}/{case['id']}", json={"status": "sent"})).json()
        assert case["status"] == "sent" and case["closed_at"] is None
        case = (await c.patch(f"{url}/{case['id']}", json={"status": "failed"})).json()
        assert case["status"] == "failed" and case["closed_at"] is not None
        case = (await c.patch(f"{url}/{case['id']}", json={"status": "pending"})).json()
        assert case["sent_at"] is None and case["closed_at"] is None
        # Una nota sin cambio de estado.
        case = (await c.patch(f"{url}/{case['id']}", json={"note": "Sin novedad"})).json()
        assert case["events"][0]["kind"] == "note"


async def test_correo_y_evidencias_del_caso(api, world):
    url = cases_url(world)
    async with login("ana") as c:
        # Lo subido antes de crear el caso es del activo, y pasa al caso al crearlo.
        email = await upload(c, world, "Correo enviado · Phishing")
        extra = await upload(c, world, "captura nueva")
        assert email["case_id"] is None
        res = await c.post(
            url,
            json=case_body(
                world,
                status="sent",
                email_evidence_id=email["id"],
                evidence_ids=[extra["id"]],
            ),
        )
        assert res.status_code == 201, res.text
        case = res.json()
        assert case["email_evidence_id"] == email["id"]

        # Subir directamente al caso.
        direct = await upload(c, world, "otra", case_id=case["id"])
        assert direct["case_id"] == case["id"]
        # Anexar una del activo (p. ej. la de una herramienta).
        res = await c.post(
            f"{url}/{case['id']}/evidence/attach", json={"evidence_ids": [str(world["evidence"])]}
        )
        assert res.status_code == 200, res.text

        evidence = (await c.get(f"/api/v1/assets/{world['asset']}/evidence")).json()
        owners = {e["title"]: e["case_id"] for e in evidence}
        assert owners == {
            "Correo enviado · Phishing": case["id"],
            "captura nueva": case["id"],
            "otra": case["id"],
            "captura": case["id"],
        }

        # Lo que ya es de un caso no se anexa a otro.
        other = (await c.post(url, json=case_body(world))).json()
        res = await c.post(
            f"{url}/{other['id']}/evidence/attach", json={"evidence_ids": [extra["id"]]}
        )
        assert res.status_code == 422
        # Ni evidencias de otro activo.
        res = await c.post(
            url, json=case_body(world, evidence_ids=[str(world["foreign_evidence"])])
        )
        assert res.status_code == 422
        # Subir a un caso de otro activo, no.
        res = await c.post(
            f"/api/v1/assets/{world['asset']}/evidence",
            data={"title": "x", "case_id": str(world["asset"])},
            files={"file": ("x.txt", b"x", "text/plain")},
        )
        assert res.status_code == 404


async def test_validacion(api, world):
    url = cases_url(world)
    async with login("ana") as c:
        res = await c.post(url, json=case_body(world, provider_id=str(world["asset"])))
        assert res.status_code == 422 and "proveedor" in res.json()["detail"]
        res = await c.post(url, json=case_body(world, channel_value="   "))
        assert res.status_code == 422
        res = await c.post(url, json=case_body(world, status="succeeded"))
        assert res.status_code == 422  # Se crea pendiente de enviar o enviado.


async def test_solo_se_borran_los_pendientes(api, world):
    url = cases_url(world)
    async with login("ana") as c:
        draft = (await c.post(url, json=case_body(world))).json()
        sent = (await c.post(url, json=case_body(world, status="sent"))).json()
        evidence = await upload(c, world, "del borrador", case_id=draft["id"])
        assert (await c.delete(f"{url}/{sent['id']}")).status_code == 409
        assert (await c.delete(f"{url}/{draft['id']}")).status_code == 204
        assert (await c.delete(f"{url}/{draft['id']}")).status_code == 404
        # Su evidencia vuelve al activo.
        listed = (await c.get(f"/api/v1/assets/{world['asset']}/evidence")).json()
        assert next(e for e in listed if e["id"] == evidence["id"])["case_id"] is None


async def test_permisos_y_visibilidad(api, world):
    async with login("lector") as c:
        assert (await c.post(cases_url(world), json=case_body(world))).status_code == 403
        assert (await c.get(cases_url(world))).status_code == 200
    async with login("ana") as c:
        # Activo de un cliente que no ve: 404, como si no existiera.
        res = await c.post(cases_url(world, "other"), json=case_body(world))
        assert res.status_code == 404
        assert (await c.get(cases_url(world, "other"))).status_code == 404


async def test_lista_de_casos(api, world):
    async with login("lector") as c:
        assert (await c.get("/api/v1/cases")).json() == {"items": [], "total": 0}
    async with login("lector") as reader, login("ana") as ana:
        await ana.post(
            cases_url(world), json=case_body(world, status="sent", reference="TICKET-9")
        )
        page = (await reader.get("/api/v1/cases")).json()
        assert page["total"] == 1
        [item] = page["items"]
        assert item["asset"]["value"] == "phish-a.example" and item["number"] == 1
        assert item["asset"]["client"]["name"] == "A"
        assert item["provider_name"] == "Registrador Ejemplo"
        assert item["status"] == "sent" and item["reference"] == "TICKET-9"

        for query, expected in [
            ("open=true", 1),
            ("open=false", 0),
            ("status=sent", 1),
            ("status=succeeded", 0),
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
    url = f"{cases_url(world)}/parse-email"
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
        # Ni lo guarda ni abre ningún caso.
        assert (await c.get(cases_url(world))).json() == []
        other = f"{cases_url(world, 'other')}/parse-email"
        res = await c.post(other, files={"file": ("enviado.eml", eml, "message/rfc822")})
        assert res.status_code == 404
    async with login("lector") as c:
        res = await c.post(url, files={"file": ("enviado.eml", eml, "message/rfc822")})
        assert res.status_code == 403
