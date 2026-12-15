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

        # Milestone 3: Visual Rig Editor update
        upd = client.put(
            f"/api/rig/update/{cid}",
            json={"parts": [{"id": "face", "pivot": [128, 110], "zIndex": 35}]},
        )
        assert upd.status_code == 200
        assert upd.json()["ok"] is True
    finally:
        shutil.rmtree(custom_rigs_root() / cid, ignore_errors=True)


def test_vtuber_ai_chat_and_stream():
    res = client.post("/api/ai/chat", json={"message": "Wow this is awesome!", "provider": "local"})
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    assert body["expression"] in ("happy", "surprised")
    assert len(body["keyframes"]) >= 2

    st = client.post("/api/ai/stream-chat", json={"platform": "twitch", "author": "Viewer1", "text": "Hello!"})
    assert st.status_code == 200
    assert st.json()["ok"] is True


def test_osc_codec_and_status():
    from yuki_backend.routers.osc_bridge import decode_osc_packet, encode_osc_message

    pkt = encode_osc_message("/VMC/Ext/Blend/Val", ["Blink_L", 0.75])
    decoded = decode_osc_packet(pkt)
    assert len(decoded) == 1
    assert decoded[0][0] == "/VMC/Ext/Blend/Val"
    assert decoded[0][1][0] == "Blink_L"
    assert abs(decoded[0][1][1] - 0.75) < 1e-5

    st = client.get("/api/osc/status")
    assert st.status_code == 200
    assert st.json()["running"] is False


def test_workspace_sqlite_crud():
    create = client.post(
        "/api/workspace/timelines",
        json={"id": "pytest-tl-1", "name": "Test Wave", "payload": {"keyframes": []}},
    )
    assert create.status_code == 200
    assert create.json()["ok"] is True

    listing = client.get("/api/workspace/timelines")
    assert listing.status_code == 200
    assert any(item["id"] == "pytest-tl-1" for item in listing.json()["items"])

    deleted = client.delete("/api/workspace/timelines/pytest-tl-1")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True


def test_psd_out_of_bounds_layers():
    from PIL import Image
    from yuki_backend.routers.export_pipeline import build_psd_bytes

    img = Image.new("RGBA", (64, 64), (255, 0, 128, 200))
    # Negative coords and overflowing right/bottom coords must not raise ValueError
    psd = build_psd_bytes(
        100,
        100,
        [
            ("neg_layer", -20, -10, img),
            ("overflow_layer", 70, 80, img),
            ("fully_outside", 200, 200, img),
        ],
    )
    assert psd[:4] == b"8BPS"
