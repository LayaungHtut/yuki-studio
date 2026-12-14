"""Desktop Pet Bridge HTTP + WebSocket router (/api/pet/* and /ws/pet-bridge)."""

from __future__ import annotations

import subprocess
import uuid
from typing import Any

from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect

from ..config import settings

router = APIRouter(tags=["pet-bridge"])


class PetBridgeHub:
    def __init__(self) -> None:
        self.studios: dict[str, WebSocket] = {}
        self.pets: dict[str, WebSocket] = {}
        self.last_state: dict[str, Any] | None = None
        self.click_through: bool = False
        self.always_on_top: bool = True

    def status(self) -> dict[str, Any]:
        return {
            "available": True,
            "running": len(self.pets) > 0,
            "studioCount": len(self.studios),
            "petCount": len(self.pets),
            "clickThrough": self.click_through,
            "alwaysOnTop": self.always_on_top,
        }

    async def broadcast(self, message: dict[str, Any], target: str = "all") -> None:
        buckets: list[dict[str, WebSocket]] = []
        if target in ("all", "studio"):
            buckets.append(self.studios)
        if target in ("all", "pet"):
            buckets.append(self.pets)
        for bucket in buckets:
            for cid, ws in list(bucket.items()):
                try:
                    await ws.send_json(message)
                except Exception:
                    bucket.pop(cid, None)


pet_hub = PetBridgeHub()


@router.get("/api/pet/status")
async def get_pet_status() -> dict[str, Any]:
    return pet_hub.status()


@router.post("/api/pet/config")
async def post_pet_config(request: Request) -> dict[str, Any]:
    body = await request.json()
    if isinstance(body.get("clickThrough"), bool):
        pet_hub.click_through = body["clickThrough"]
    if isinstance(body.get("alwaysOnTop"), bool):
        pet_hub.always_on_top = body["alwaysOnTop"]
    st = pet_hub.status()
    await pet_hub.broadcast({"type": "pet:status", "status": st})
    return {"ok": True, "status": st}


@router.post("/api/pet/launch")
async def post_pet_launch(request: Request) -> dict[str, Any]:
    """Launch the Electron frameless always-on-top Desktop Pet overlay if Electron is installed."""
    try:
        body = await request.json()
    except Exception:
        body = {}
    studio_url = str(body.get("url") or "http://127.0.0.1:5173/?pet=1")
    pet_main = settings.project_root / "electron" / "pet-main.cjs"
    electron_bin = settings.project_root / "node_modules" / ".bin" / "electron.cmd"
    if not pet_main.is_file():
        return {"ok": False, "error": "electron/pet-main.cjs not found"}
    if not electron_bin.is_file():
        return {
            "ok": False,
            "error": "Electron is not installed yet. Run `npm install -D electron koffi` to enable native desktop overlay, or use browser Pet mode (?pet=1).",
        }
    subprocess.Popen([str(electron_bin), str(pet_main), studio_url], cwd=str(settings.project_root))
    return {"ok": True, "launched": True, "url": studio_url}


@router.websocket("/ws/pet-bridge")
async def ws_pet_bridge(ws: WebSocket, role: str = "studio") -> None:
    await ws.accept()
    cid = f"pet-{uuid.uuid4().hex[:8]}"
    is_pet = role == "pet"
    if is_pet:
        pet_hub.pets[cid] = ws
        if pet_hub.last_state is not None:
            await ws.send_json({"type": "pet:state", "state": pet_hub.last_state})
    else:
        pet_hub.studios[cid] = ws

    await pet_hub.broadcast({"type": "pet:status", "status": pet_hub.status()})
    try:
        while True:
            msg = await ws.receive_json()
            msg_type = msg.get("type")
            if not is_pet and msg_type == "pet:state":
                pet_hub.last_state = msg.get("state")
                await pet_hub.broadcast(msg, target="pet")
            elif not is_pet and msg_type == "pet:frame":
                await pet_hub.broadcast(msg, target="pet")
            elif is_pet and msg_type == "pet:event":
                await pet_hub.broadcast(msg, target="studio")
    except WebSocketDisconnect:
        pass
    finally:
        if is_pet:
            pet_hub.pets.pop(cid, None)
        else:
            pet_hub.studios.pop(cid, None)
        await pet_hub.broadcast({"type": "pet:status", "status": pet_hub.status()})
