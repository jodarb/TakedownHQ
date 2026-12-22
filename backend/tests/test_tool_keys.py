"""Claves de API de las herramientas: guardadas desde la web (cifradas) o en el .env."""

import pytest
from cryptography.fernet import Fernet

from app.core import secrets
from app.core.config import settings as app_config
from app.models.tool import ToolConfig
from app.models.user import UserRole
from app.services import tool_key_service
from app.tools import TOOLS
from tests.test_variants import _user, api


@pytest.fixture
def fernet_key(monkeypatch):
    monkeypatch.setattr(secrets.settings, "secrets_encryption_key", Fernet.generate_key().decode())


def test_resolve_web_manda_sobre_env(monkeypatch, fernet_key):
    tool = TOOLS["reputation"]
    monkeypatch.setattr(app_config, "virustotal_api_key", "del-env")
    monkeypatch.setattr(app_config, "urlhaus_auth_key", "uh-env")
    monkeypatch.setattr(app_config, "google_safe_browsing_key", None)
    monkeypatch.setattr(app_config, "urlscan_api_key", None)
    config = ToolConfig(tool_key="reputation", api_keys={"virustotal": secrets.encrypt("web")})
    assert tool_key_service.resolve(tool, config) == {"virustotal": "web", "urlhaus": "uh-env"}
    by_name = {k["name"]: k for k in tool_key_service.describe(tool, config)}
    assert by_name["virustotal"]["source"] == "web"
    assert by_name["virustotal"]["in_env"] is True
    assert by_name["urlhaus"]["source"] == "env"
    assert by_name["safebrowsing"]["source"] is None


def test_clave_que_no_descifra_no_cae_al_env(monkeypatch, fernet_key):
    tool = TOOLS["reputation"]
    monkeypatch.setattr(app_config, "virustotal_api_key", "del-env")
    stored = secrets.encrypt("web")
    monkeypatch.setattr(secrets.settings, "secrets_encryption_key", Fernet.generate_key().decode())
    config = ToolConfig(tool_key="reputation", api_keys={"virustotal": stored})
    assert "virustotal" not in tool_key_service.resolve(tool, config)
    [vt] = [k for k in tool_key_service.describe(tool, config) if k["name"] == "virustotal"]
    assert vt["source"] == "web" and vt["error"]


def test_clean():
    assert tool_key_service.clean("  abc123  ") == "abc123"
    for bad in ("", "con espacio", "ñ", "x" * 513):
        with pytest.raises(tool_key_service.ToolKeyError):
            tool_key_service.clean(bad)


async def test_api(db, monkeypatch, fernet_key):
    monkeypatch.setattr(app_config, "virustotal_api_key", None)
    analyst = await _user(db, UserRole.ANALYST)
    admin = await _user(db, UserRole.ADMIN)
    url = "/api/v1/tools/reputation/api-keys"
    async with api(db, analyst) as c:
        assert (await c.put(url, json={"keys": {"virustotal": "x"}})).status_code == 403
    async with api(db, admin) as c:
        res = await c.put(url, json={"keys": {"virustotal": "secreto-vt"}})
        assert res.status_code == 200, res.text
        assert "secreto-vt" not in res.text
        [vt] = [k for k in res.json()["api_keys"] if k["name"] == "virustotal"]
        assert vt["source"] == "web"
        listed = (await c.get("/api/v1/tools")).text
        assert "secreto-vt" not in listed
        assert (await c.put(url, json={"keys": {"otra": "x"}})).status_code == 422
        assert (await c.put(url, json={"keys": {"virustotal": "a b"}})).status_code == 422
        config = await db.get(ToolConfig, "reputation")
        await db.refresh(config)
        assert config.api_keys["virustotal"].startswith(secrets.PREFIX)
        assert tool_key_service.resolve(TOOLS["reputation"], config)["virustotal"] == "secreto-vt"
        res = await c.put(url, json={"keys": {"virustotal": None}})
        [vt] = [k for k in res.json()["api_keys"] if k["name"] == "virustotal"]
        assert vt["source"] is None
