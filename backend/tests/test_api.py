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


def test_rig_inspect_langcore():
    res = client.get("/api/rig/inspect/langcore")
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    assert body["partCount"] > 20
    assert body["missingParts"] == []


def test_export_psd_langcore():
    res = client.get("/api/export/psd/langcore")
    assert res.status_code == 200
    assert res.content[:4] == b"8BPS"


def test_pet_status():
    res = client.get("/api/pet/status")
    assert res.status_code == 200
    body = res.json()
    assert body["available"] is True
    assert body["running"] is False


def test_rig_creator_roundtrip():
    import io
    import shutil
    from PIL import Image
    from yuki_backend.routers.rig_creator import custom_rigs_root

    img = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    for x in range(80, 176):
        for y in range(60, 160):
            img.putpixel((x, y), (56, 189, 248, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)

    cid = "pytest-demo-rig"
    try:
        res = client.post(
            "/api/rig/create",
            data={"name": "Pytest Demo", "char_id": cid, "accent": "#38bdf8"},
            files=[("files", ("face.png", buf.getvalue(), "image/png"))],
        )
        assert res.status_code == 200
        body = res.json()
        assert body["ok"] is True
        assert body["partCount"] == 1
        assert body["pack"]["id"] == cid
    finally:
        shutil.rmtree(custom_rigs_root() / cid, ignore_errors=True)
