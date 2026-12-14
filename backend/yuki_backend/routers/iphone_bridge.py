"""VTube Studio iPhone ARKit UDP -> SSE bridge (/api/iphone/*)."""

from __future__ import annotations

import asyncio
import json
import socket
import time
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse

router = APIRouter(tags=["iphone-bridge"])

DEFAULT_IPHONE_PORT = 21412
PREFERRED_LISTEN_PORT = 11125


def get_local_lan_ips() -> list[str]:
    ips: set[str] = set()
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127."):
                ips.add(ip)
    except Exception:
        pass
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if not ip.startswith("127."):
                ips.add(ip)
    except Exception:
        pass

    def rank(ip: str) -> int:
        if ip.startswith("192.168."):
            return 0
        if ip.startswith("10."):
            return 1
        if ip.startswith("172."):
            return 2
        if ip.startswith("198.18.") or ip.startswith("169.254."):
            return 9
        return 5

    return sorted(ips, key=rank)


def normalize_tracking_payload(raw: dict[str, Any]) -> dict[str, Any]:
    face_found = bool(raw.get("FaceFound", raw.get("faceFound", False)))
    rot = raw.get("Rotation") or raw.get("rotation") or {}
    pos = raw.get("Position") or raw.get("position") or {}
    eye_l = raw.get("EyeLeft") or raw.get("eyeLeft") or {}
    eye_r = raw.get("EyeRight") or raw.get("eyeRight") or {}
    hotkey = raw.get("Hotkey", raw.get("hotkey", -1))
    if not isinstance(hotkey, (int, float)):
        hotkey = -1
    timestamp = float(raw.get("Timestamp", raw.get("timestamp", time.time() * 1000)))

    blend_shapes: dict[str, float] = {}
    raw_bs = raw.get("BlendShapes", raw.get("blendShapes"))
    if isinstance(raw_bs, list):
        for item in raw_bs:
            if isinstance(item, dict) and isinstance(item.get("k"), str) and item["k"]:
                k = item["k"]
                key = k[0].lower() + k[1:]
                try:
                    blend_shapes[key] = float(item.get("v", 0))
                except (TypeError, ValueError):
                    blend_shapes[key] = 0.0
    elif isinstance(raw_bs, dict):
        for k, v in raw_bs.items():
            if isinstance(k, str) and k:
                key = k[0].lower() + k[1:]
                try:
                    blend_shapes[key] = float(v)
                except (TypeError, ValueError):
                    blend_shapes[key] = 0.0

    def vec3(d: dict[str, Any], alt_keys: tuple[str, str, str] = ("x", "y", "z")) -> dict[str, float]:
        return {
            "x": float(d.get("x", d.get(alt_keys[0], 0)) or 0),
            "y": float(d.get("y", d.get(alt_keys[1], 0)) or 0),
            "z": float(d.get("z", d.get(alt_keys[2], 0)) or 0),
        }

    return {
        "timestamp": timestamp,
        "hotkey": int(hotkey),
        "faceFound": face_found,
        "rotation": vec3(rot, ("yaw", "pitch", "roll")),
        "position": vec3(pos),
        "eyeLeft": vec3(eye_l),
        "eyeRight": vec3(eye_r),
        "blendShapes": blend_shapes,
    }


class _VtsUdpProtocol(asyncio.DatagramProtocol):
    def __init__(self, controller: IPhoneBridgeController) -> None:
        self.controller = controller

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        self.controller.on_datagram(data)


class IPhoneBridgeController:
    def __init__(self) -> None:
        self.transport: asyncio.DatagramTransport | None = None
        self.listen_port: int = 0
        self.connected: bool = False
        self.iphone_ip: str = ""
        self.iphone_port: int = DEFAULT_IPHONE_PORT
        self.last_packet_at: float = 0.0
        self.packets_in_window: int = 0
        self.pps: int = 0
        self.last_error: str | None = None
        self._keepalive_task: asyncio.Task[None] | None = None
        self._pps_task: asyncio.Task[None] | None = None
        self.subscribers: set[asyncio.Queue[str]] = set()
        self.control_state: dict[str, Any] = {
            "characterId": "langcore",
            "expressionId": "default",
            "partVisibility": {},
            "calibrateSeq": 0,
            "trackingConfig": None,
        }

    def get_status(self) -> dict[str, Any]:
        now = time.time()
        receiving = self.connected and self.last_packet_at > 0 and (now - self.last_packet_at) < 1.8
        return {
            "connected": self.connected,
            "receiving": receiving,
            "iphoneIp": self.iphone_ip,
            "iphonePort": self.iphone_port,
            "listenPort": self.listen_port,
            "pps": self.pps if receiving else 0,
            "pcIps": get_local_lan_ips(),
            "lastError": self.last_error,
            "controlState": self.control_state,
        }

    def broadcast(self, event_name: str, payload: Any) -> None:
        if not self.subscribers:
            return
        msg = f"event: {event_name}\ndata: {json.dumps(payload, separators=(',', ':'))}\n\n"
        for q in list(self.subscribers):
            if q.full():
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                q.put_nowait(msg)
            except Exception:
                pass

    def on_datagram(self, data: bytes) -> None:
        try:
            raw = json.loads(data.decode("utf-8"))
            if not isinstance(raw, dict):
                return
            normalized = normalize_tracking_payload(raw)
            self.last_packet_at = time.time()
            self.packets_in_window += 1
            normalized["pps"] = self.pps
            self.broadcast("tracking", normalized)
        except Exception:
            pass

    async def ensure_udp(self) -> None:
        if self.transport is not None:
            return
        loop = asyncio.get_running_loop()
        for port in (PREFERRED_LISTEN_PORT, 0):
            try:
                transport, _ = await loop.create_datagram_endpoint(
                    lambda: _VtsUdpProtocol(self),
                    local_addr=("0.0.0.0", port),
                )
                self.transport = transport
                sockname = transport.get_extra_info("sockname")
                self.listen_port = int(sockname[1]) if sockname else port
                break
            except OSError:
                continue

        if self._pps_task is None or self._pps_task.done():
            self._pps_task = asyncio.create_task(self._pps_loop())

    async def _pps_loop(self) -> None:
        while True:
            await asyncio.sleep(1.0)
            self.pps = self.packets_in_window
            self.packets_in_window = 0
            if self.subscribers:
                self.broadcast("status", self.get_status())

    def _send_handshake(self) -> None:
        if not self.transport or not self.iphone_ip:
            return
        req = json.dumps(
            {
                "messageType": "iOSTrackingDataRequest",
                "time": 1.0,
                "sentBy": "YukiStudio",
                "ports": [self.listen_port],
            }
        ).encode("utf-8")
        try:
            self.transport.sendto(req, (self.iphone_ip, self.iphone_port))
            self.last_error = None
        except OSError as exc:
            self.last_error = str(exc)

    async def _keepalive_loop(self) -> None:
        while self.connected:
            self._send_handshake()
            await asyncio.sleep(1.5)

    async def connect(self, ip: str, port: int = DEFAULT_IPHONE_PORT) -> dict[str, Any]:
        ip = (ip or "").strip()
        if not ip:
            raise ValueError("iPhone IP address is required")
        self.iphone_ip = ip
        self.iphone_port = int(port or DEFAULT_IPHONE_PORT)
        await self.ensure_udp()
        self.connected = True
        self.last_error = None
        if self._keepalive_task and not self._keepalive_task.done():
            self._keepalive_task.cancel()
        self._keepalive_task = asyncio.create_task(self._keepalive_loop())
        st = self.get_status()
        self.broadcast("status", st)
        return st

    def disconnect(self) -> dict[str, Any]:
        self.connected = False
        if self._keepalive_task and not self._keepalive_task.done():
            self._keepalive_task.cancel()
        self.last_packet_at = 0.0
        self.pps = 0
        self.packets_in_window = 0
        st = self.get_status()
        self.broadcast("status", st)
        return st

    def update_control(self, patch: dict[str, Any]) -> dict[str, Any]:
        if isinstance(patch, dict):
            part_vis = dict(self.control_state.get("partVisibility") or {})
            if isinstance(patch.get("partVisibility"), dict):
                part_vis.update(patch["partVisibility"])
            self.control_state = {**self.control_state, **patch, "partVisibility": part_vis}
            self.broadcast("control", self.control_state)
        return self.control_state

    def close(self) -> None:
        self.disconnect()
        if self._pps_task and not self._pps_task.done():
            self._pps_task.cancel()
        if self.transport is not None:
            self.transport.close()
            self.transport = None
            self.listen_port = 0


iphone_bridge = IPhoneBridgeController()


@router.get("/api/iphone/status")
async def get_iphone_status() -> dict[str, Any]:
    return iphone_bridge.get_status()


@router.post("/api/iphone/connect")
async def post_iphone_connect(request: Request) -> JSONResponse:
    body = await request.json()
    try:
        st = await iphone_bridge.connect(
            str(body.get("ip", "")),
            int(body.get("port", DEFAULT_IPHONE_PORT)),
        )
        return JSONResponse({"ok": True, "status": st})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


@router.post("/api/iphone/disconnect")
async def post_iphone_disconnect() -> dict[str, Any]:
    return {"ok": True, "status": iphone_bridge.disconnect()}


@router.post("/api/iphone/control")
async def post_iphone_control(request: Request) -> dict[str, Any]:
    body = await request.json()
    return {"ok": True, "controlState": iphone_bridge.update_control(body)}


@router.get("/api/iphone/stream")
async def get_iphone_stream(request: Request) -> StreamingResponse:
    queue: asyncio.Queue[str] = asyncio.Queue(maxsize=64)
    iphone_bridge.subscribers.add(queue)

    async def event_generator():
        try:
            yield f"event: status\ndata: {json.dumps(iphone_bridge.get_status())}\n\n"
            yield f"event: control\ndata: {json.dumps(iphone_bridge.control_state)}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    chunk = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield chunk
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
        finally:
            iphone_bridge.subscribers.discard(queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
