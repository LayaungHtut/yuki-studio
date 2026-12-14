"""Smoke tests for Yuki Studio FastAPI backend."""

from fastapi.testclient import TestClient

from yuki_backend.main import app

client = TestClient(app)


def test_health():
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    assert body["service"] == "yuki-studio-backend"


def test_presence():
    res = client.post("/api/presence", json={"id": "test-session-1"})
    assert res.status_code == 200
    assert res.json()["count"] >= 1


def test_obs_status():
    res = client.get("/api/obs/status")
    assert res.status_code == 200
    body = res.json()
    assert body["available"] is True
    assert body["studioCount"] == 0
    assert body["obsCount"] == 0


def test_agent_status():
    res = client.get("/api/agent/status")
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    assert body["connectedClients"] == 0
    assert body["state"] == "idle"


def test_iphone_status():
    res = client.get("/api/iphone/status")
    assert res.status_code == 200
    body = res.json()
    assert body["connected"] is False
    assert isinstance(body["pcIps"], list)


def test_characters_list():
    res = client.get("/api/characters")
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    assert isinstance(body["packs"], list)
