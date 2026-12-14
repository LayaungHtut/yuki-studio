"""OBS Mirror WebSocket + HTTP bridge (/api/obs/status and /ws/obs-mirror)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter(tags=["obs-bridge"])


class ObsBridgeHub:
    def __init__(self) -> None:
        self.studios: dict[str, WebSocket] = {}
        self.obs_clients: dict[str, WebSocket] = {}
        self.primary_studio_id: str | None = None
        self.last_snapshot: dict[str, Any] | None = None

    def status_for(self, client_id: str | None = None) -> dict[str, Any]:
        out: dict[str, Any] = {
            "available": True,
            "studioCount": len(self.studios),
            "obsCount": len(self.obs_clients),
        }
        if client_id is not None and client_id in self.studios:
            out["isPrimary"] = client_id == self.primary_studio_id
        return out

    async def broadcast_status(self) -> None:
        for cid, ws in list(self.studios.items()):
            try:
                await ws.send_json({"type": "obs:status", "status": self.status_for(cid)})
            except Exception:
                self.studios.pop(cid, None)
        obs_status = self.status_for()
        studio_connected = len(self.studios) > 0
        for cid, ws in list(self.obs_clients.items()):
            try:
                await ws.send_json({"type": "obs:status", "status": obs_status})
                await ws.send_json({"type": "studio:connection", "connected": studio_connected})
            except Exception:
                self.obs_clients.pop(cid, None)

    async def relay_to_obs(self, message: dict[str, Any]) -> None:
        for cid, ws in list(self.obs_clients.items()):
            try:
                await ws.send_json(message)
            except Exception:
                self.obs_clients.pop(cid, None)

    def _refresh_primary(self) -> None:
        if self.primary_studio_id in self.studios:
            return
        self.primary_studio_id = next(iter(self.studios), None)


obs_hub = ObsBridgeHub()


@router.get("/api/obs/status")
async def get_obs_status() -> dict[str, Any]:
    return obs_hub.status_for()


@router.websocket("/ws/obs-mirror")
async def ws_obs_mirror(ws: WebSocket, role: str = "studio") -> None:
    await ws.accept()
    client_id = f"obs-{uuid.uuid4().hex[:8]}"
    is_obs = role == "obs"

    if is_obs:
        obs_hub.obs_clients[client_id] = ws
        if obs_hub.last_snapshot is not None:
            await ws.send_json({"type": "state:sync", "state": obs_hub.last_snapshot})
    else:
        obs_hub.studios[client_id] = ws
        obs_hub._refresh_primary()

    await obs_hub.broadcast_status()

    try:
        while True:
            msg = await ws.receive_json()
            if is_obs:
                continue
            if client_id != obs_hub.primary_studio_id:
                continue
            msg_type = msg.get("type")
            if msg_type == "state:sync" and isinstance(msg.get("state"), dict):
                obs_hub.last_snapshot = msg["state"]
                await obs_hub.relay_to_obs(msg)
            elif msg_type == "frame:params" and isinstance(msg.get("frame"), dict):
                await obs_hub.relay_to_obs(msg)
    except WebSocketDisconnect:
        pass
    finally:
        if is_obs:
            obs_hub.obs_clients.pop(client_id, None)
        else:
            obs_hub.studios.pop(client_id, None)
            obs_hub._refresh_primary()
        await obs_hub.broadcast_status()
