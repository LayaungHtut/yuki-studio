"""Agent Driver HTTP + WebSocket bridge (/api/agent/* and /ws/agent-driver)."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse

from ..config import settings

router = APIRouter(tags=["agent-driver"])


@dataclass
class ConnectedAgentClient:
    client_id: str
    role: str
    ws: WebSocket
    connected_at: int
    capabilities: dict[str, Any] = field(default_factory=dict)

    def to_info(self, is_primary: bool) -> dict[str, Any]:
        caps = self.capabilities
        return {
            "clientId": self.client_id,
            "primary": is_primary,
            "connectedAt": self.connected_at,
            "role": caps.get("role", self.role),
            "characterId": caps.get("characterId", "langcore"),
            "availableCharacters": caps.get("availableCharacters", []),
            "expressions": caps.get("expressions", []),
            "props": caps.get("props", []),
            "canRecord": bool(caps.get("canRecord", False)),
            "paused": bool(caps.get("paused", False)),
        }


class AgentDriverHub:
    def __init__(self) -> None:
        self.clients: dict[str, ConnectedAgentClient] = {}
        self.primary_client_id: str | None = None
        self.semantic_state: str = "idle"
        self.active_request_id: str | None = None
        self.queue_length: int = 0
        self.last_event: dict[str, Any] | None = None

    def _pick_primary(self) -> str | None:
        if not self.clients:
            return None
        # Prefer non-paused pet, then non-paused studio, then any connected client
        ordered = sorted(self.clients.values(), key=lambda c: c.connected_at)
        for role in ("pet", "studio"):
            for client in ordered:
                if client.role == role and not client.capabilities.get("paused", False):
                    return client.client_id
        return ordered[0].client_id

    async def _reconcile_primary(self) -> None:
        new_primary = self._pick_primary()
        if new_primary == self.primary_client_id:
            return
        self.primary_client_id = new_primary
        for cid, client in list(self.clients.items()):
            try:
                await client.ws.send_json({"type": "role:primary", "primary": cid == new_primary})
            except Exception:
                self.clients.pop(cid, None)

    async def register(self, ws: WebSocket, role: str) -> ConnectedAgentClient:
        await ws.accept()
        client_id = f"agent-{uuid.uuid4().hex[:10]}"
        client = ConnectedAgentClient(
            client_id=client_id,
            role="pet" if role == "pet" else "studio",
            ws=ws,
            connected_at=int(time.time() * 1000),
            capabilities={"role": role, "characterId": "langcore", "availableCharacters": [], "expressions": [], "props": [], "canRecord": False},
        )
        self.clients[client_id] = client
        self.primary_client_id = self._pick_primary()
        await ws.send_json(
            {
                "type": "welcome",
                "clientId": client_id,
                "primary": client_id == self.primary_client_id,
            }
        )
        await self._reconcile_primary()
        return client

    async def unregister(self, client_id: str) -> None:
        self.clients.pop(client_id, None)
        await self._reconcile_primary()

    def resolve_targets(self, target: str) -> list[ConnectedAgentClient]:
        if not self.clients:
            return []
        if target == "all":
            return list(self.clients.values())
        if target in ("studio", "pet"):
            return [c for c in self.clients.values() if c.role == target]
        # Default: primary
        if self.primary_client_id and self.primary_client_id in self.clients:
            return [self.clients[self.primary_client_id]]
        return [next(iter(self.clients.values()))]

    def get_status(self) -> dict[str, Any]:
        return {
            "ok": True,
            "connectedClients": len(self.clients),
            "primaryClientId": self.primary_client_id,
            "clients": [
                c.to_info(c.client_id == self.primary_client_id)
                for c in self.clients.values()
            ],
            "state": self.semantic_state,
            "activeRequestId": self.active_request_id,
            "queueLength": self.queue_length,
            "lastEvent": self.last_event,
        }


hub = AgentDriverHub()


@router.get("/api/agent/status")
@router.get("/api/agent/capabilities")
async def get_agent_status() -> dict[str, Any]:
    return hub.get_status()


@router.post("/api/agent/perform")
async def post_agent_perform(request: Request) -> dict[str, Any]:
    payload: dict[str, Any] = await request.json()
    target = str(payload.get("target") or "primary")
    mode = "interrupt" if payload.get("mode") == "interrupt" else "queue"
    request_id = str(payload.get("requestId") or f"req-{uuid.uuid4().hex[:10]}")

    targets = hub.resolve_targets(target)
    if not targets:
        raise HTTPException(status_code=503, detail="No connected Studio or Desktop Pet client")

    delivered = 0
    for client in targets:
        is_primary = client.client_id == hub.primary_client_id
        msg = {
            "type": "perform",
            "requestId": request_id,
            "mode": mode,
            "payload": payload,
            "allowAudio": is_primary or target != "all",
            "allowRecord": is_primary and bool(payload.get("record")),
        }
        try:
            await client.ws.send_json(msg)
            delivered += 1
        except Exception:
            await hub.unregister(client.client_id)

    hub.active_request_id = request_id
    return {"ok": True, "requestId": request_id, "delivered": delivered}


@router.post("/api/agent/state")
async def post_agent_state(request: Request) -> dict[str, Any]:
    payload: dict[str, Any] = await request.json()
    target = str(payload.get("target") or "primary")
    request_id = str(payload.get("requestId") or f"state-{uuid.uuid4().hex[:10]}")
    if isinstance(payload.get("state"), str):
        hub.semantic_state = payload["state"]

    targets = hub.resolve_targets(target)
    delivered = 0
    for client in targets:
        try:
            await client.ws.send_json(
                {
                    "type": "state",
                    "requestId": request_id,
                    "payload": payload,
                }
            )
            delivered += 1
        except Exception:
            await hub.unregister(client.client_id)

    return {"ok": True, "requestId": request_id, "state": hub.semantic_state, "delivered": delivered}


@router.post("/api/agent/interrupt")
@router.post("/api/agent/stop")
async def post_agent_interrupt(request: Request) -> dict[str, Any]:
    try:
        payload: dict[str, Any] = await request.json()
    except Exception:
        payload = {}
    target = str(payload.get("target") or "all")
    reset_state = bool(payload.get("resetState", False))
    request_id = str(payload.get("requestId") or f"int-{uuid.uuid4().hex[:10]}")
    if reset_state:
        hub.semantic_state = "idle"
    hub.active_request_id = None
    hub.queue_length = 0

    targets = hub.resolve_targets(target)
    delivered = 0
    for client in targets:
        try:
            await client.ws.send_json(
                {
                    "type": "interrupt",
                    "requestId": request_id,
                    "resetState": reset_state,
                }
            )
            delivered += 1
        except Exception:
            await hub.unregister(client.client_id)

    return {"ok": True, "requestId": request_id, "delivered": delivered}


@router.get("/api/agent/audio/{filename:path}")
async def get_agent_audio(filename: str) -> FileResponse:
    base = settings.audio_dir
    resolved = (base / filename).resolve()
    if not str(resolved).startswith(str(base)) or not resolved.is_file():
        raise HTTPException(status_code=404, detail="Audio clip not found")
    return FileResponse(resolved)


@router.post("/api/agent/upload-export")
async def post_agent_upload_export(request: Request, outputPath: str = "recording.webm") -> dict[str, Any]:
    base = settings.exports_dir
    base.mkdir(parents=True, exist_ok=True)
    clean_name = Path(outputPath).name
    if not clean_name.endswith(".webm"):
        raise HTTPException(status_code=400, detail="outputPath must end with .webm")
    dest = (base / clean_name).resolve()
    if not str(dest).startswith(str(base)):
        raise HTTPException(status_code=400, detail="Invalid export path")
    body = await request.body()
    dest.write_bytes(body)
    return {"ok": True, "outputPath": f"exports/{clean_name}", "bytes": len(body)}


@router.websocket("/ws/agent-driver")
async def ws_agent_driver(ws: WebSocket, role: str = "studio") -> None:
    client = await hub.register(ws, role)
    try:
        while True:
            msg = await ws.receive_json()
            msg_type = msg.get("type")
            if msg_type in ("hello", "capabilities") and isinstance(msg.get("capabilities"), dict):
                client.capabilities = msg["capabilities"]
                await hub._reconcile_primary()
            elif msg_type == "event":
                event = {
                    "clientId": client.client_id,
                    "role": client.role,
                    "event": msg.get("event", "state"),
                    "requestId": msg.get("requestId"),
                    "queueLength": msg.get("queueLength"),
                    "state": msg.get("state"),
                    "outputPath": msg.get("outputPath"),
                    "detail": msg.get("detail"),
                    "ts": msg.get("ts") or int(time.time() * 1000),
                }
                hub.last_event = event
                if isinstance(event.get("state"), str):
                    hub.semantic_state = event["state"]
                if isinstance(event.get("queueLength"), int):
                    hub.queue_length = event["queueLength"]
                if event["event"] in ("done", "interrupted") and event.get("requestId") == hub.active_request_id:
                    hub.active_request_id = None
    except WebSocketDisconnect:
        pass
    finally:
        await hub.unregister(client.client_id)
