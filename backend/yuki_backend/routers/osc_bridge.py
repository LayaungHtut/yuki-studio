"""Milestone 5B: Pure-Python OSC 1.0 / VMC UDP Protocol Bridge (/api/osc/*)."""

from __future__ import annotations

import asyncio
import json
import struct
import time
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

router = APIRouter(tags=["osc-bridge"])

DEFAULT_OSC_PORT = 39539

_VMC_BLEND_TO_PARAM: dict[str, str] = {
    "Blink_L": "ParamEyeLOpen",
    "Blink_R": "ParamEyeROpen",
    "A": "ParamMouthOpenY",
    "Joy": "ParamMouthForm",
    "Fun": "ParamEyeLSmile",
    "Angry": "ParamBrowLAngle",
    "Sorrow": "ParamBrowLY",
    "Surprised": "ParamEyeStarry",
}


def _pad4(data: bytes) -> bytes:
    rem = len(data) % 4
    return data if rem == 0 else data + (b"\x00" * (4 - rem))


def encode_osc_message(address: str, args: list[Any]) -> bytes:
    """Encode an OSC 1.0 binary message (supports float, int, str)."""
    out = bytearray(_pad4(address.encode("utf-8") + b"\x00"))
    tags = [","]
    payload = bytearray()
    for a in args:
        if isinstance(a, bool):
            tags.append("i")
            payload.extend(struct.pack(">i", 1 if a else 0))
        elif isinstance(a, int):
            tags.append("i")
            payload.extend(struct.pack(">i", a))
        elif isinstance(a, float):
            tags.append("f")
            payload.extend(struct.pack(">f", a))
        else:
            tags.append("s")
            payload.extend(_pad4(str(a).encode("utf-8") + b"\x00"))
    out.extend(_pad4("".join(tags).encode("ascii") + b"\x00"))
    out.extend(payload)
    return bytes(out)


def _read_osc_str(buf: bytes, offset: int) -> tuple[str, int]:
    end = buf.index(b"\x00", offset)
    text = buf[offset:end].decode("utf-8", errors="replace")
    next_off = ((end + 4) // 4) * 4
    return text, next_off


def decode_osc_packet(buf: bytes) -> list[tuple[str, list[Any]]]:
    """Decode an OSC 1.0 message or #bundle into [(address, args), ...]."""
    if not buf:
        return []
    if buf.startswith(b"#bundle\x00"):
        results: list[tuple[str, list[Any]]] = []
        off = 16
        while off + 4 <= len(buf):
            size = struct.unpack(">i", buf[off : off + 4])[0]
            off += 4
            if size <= 0 or off + size > len(buf):
                break
            results.extend(decode_osc_packet(buf[off : off + size]))
            off += size
        return results

    try:
        address, off = _read_osc_str(buf, 0)
        if off >= len(buf) or buf[off : off + 1] != b",":
            return [(address, [])]
        typetags, off = _read_osc_str(buf, off)
        args: list[Any] = []
        for tag in typetags[1:]:
            if tag == "f" and off + 4 <= len(buf):
                args.append(struct.unpack(">f", buf[off : off + 4])[0])
                off += 4
            elif tag == "i" and off + 4 <= len(buf):
                args.append(struct.unpack(">i", buf[off : off + 4])[0])
                off += 4
            elif tag == "s" and off < len(buf):
                s, off = _read_osc_str(buf, off)
                args.append(s)
        return [(address, args)]
    except Exception:
        return []


class _OscUdpProtocol(asyncio.DatagramProtocol):
    def __init__(self, hub: OscBridgeHub) -> None:
        self.hub = hub

    def datagram_received(self, data: bytes, _addr: tuple[str, int]) -> None:
        self.hub.handle_datagram(data)


class OscBridgeHub:
    def __init__(self) -> None:
        self.transport: asyncio.DatagramTransport | None = None
        self.running = False
        self.listen_port = DEFAULT_OSC_PORT
        self.packets_received = 0
        self.last_packet_at = 0.0
        self.subscribers: set[asyncio.Queue[str]] = set()

    def get_status(self) -> dict[str, Any]:
        return {
            "running": self.running,
            "listenPort": self.listen_port,
            "packetsReceived": self.packets_received,
            "active": self.running and (time.time() - self.last_packet_at < 2.0),
        }

    def handle_datagram(self, data: bytes) -> None:
        messages = decode_osc_packet(data)
        if not messages:
            return
        self.packets_received += 1
        self.last_packet_at = time.time()
        patch: dict[str, float] = {}
        for address, args in messages:
            if address.startswith("/yuki/param/") and len(args) >= 1 and isinstance(args[0], (int, float)):
                param_id = address.removeprefix("/yuki/param/")
                patch[param_id] = float(args[0])
            elif address == "/VMC/Ext/Blend/Val" and len(args) >= 2 and isinstance(args[0], str):
                mapped = _VMC_BLEND_TO_PARAM.get(args[0])
                if mapped:
                    val = float(args[1])
                    if mapped in ("ParamEyeLOpen", "ParamEyeROpen"):
                        val = max(0.0, 1.0 - val)
                    patch[mapped] = val
        if patch and self.subscribers:
            chunk = f"event: osc\ndata: {json.dumps({'params': patch, 'ts': int(time.time() * 1000)})}\n\n"
            for q in list(self.subscribers):
                if q.full():
                    try:
                        q.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                try:
                    q.put_nowait(chunk)
                except Exception:
                    pass

    async def start(self, port: int = DEFAULT_OSC_PORT) -> dict[str, Any]:
        if self.running and self.listen_port == port:
            return self.get_status()
        self.stop()
        loop = asyncio.get_running_loop()
        transport, _ = await loop.create_datagram_endpoint(
            lambda: _OscUdpProtocol(self),
            local_addr=("0.0.0.0", port),
        )
        self.transport = transport
        sockname = transport.get_extra_info("sockname")
        self.listen_port = int(sockname[1]) if sockname else port
        self.running = True
        return self.get_status()

    def stop(self) -> dict[str, Any]:
        self.running = False
        if self.transport is not None:
            self.transport.close()
            self.transport = None
        return self.get_status()

    def send(self, host: str, port: int, address: str, args: list[Any]) -> None:
        packet = encode_osc_message(address, args)
        if self.transport is not None:
            self.transport.sendto(packet, (host, port))
        else:
            import socket

            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.sendto(packet, (host, port))


osc_hub = OscBridgeHub()


@router.get("/api/osc/status")
async def get_osc_status() -> dict[str, Any]:
    return osc_hub.get_status()


@router.post("/api/osc/start")
async def post_osc_start(request: Request) -> dict[str, Any]:
    try:
        body = await request.json()
    except Exception:
        body = {}
    port = int(body.get("port") or DEFAULT_OSC_PORT)
    st = await osc_hub.start(port)
    return {"ok": True, "status": st}


@router.post("/api/osc/stop")
async def post_osc_stop() -> dict[str, Any]:
    return {"ok": True, "status": osc_hub.stop()}


@router.post("/api/osc/send")
async def post_osc_send(request: Request) -> dict[str, Any]:
    body = await request.json()
    host = str(body.get("host") or "127.0.0.1")
    port = int(body.get("port") or DEFAULT_OSC_PORT)
    address = str(body.get("address") or "/yuki/param/ParamAngleX")
    args = body.get("args") if isinstance(body.get("args"), list) else []
    osc_hub.send(host, port, address, args)
    return {"ok": True}


@router.get("/api/osc/stream")
async def get_osc_stream(request: Request) -> StreamingResponse:
    q: asyncio.Queue[str] = asyncio.Queue(maxsize=64)
    osc_hub.subscribers.add(q)

    async def gen():
        try:
            yield f"event: status\ndata: {json.dumps(osc_hub.get_status())}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    yield await asyncio.wait_for(q.get(), timeout=15.0)
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
        finally:
            osc_hub.subscribers.discard(q)

    return StreamingResponse(gen(), media_type="text/event-stream")
