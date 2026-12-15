"""Native Python PSD writer, Cubism/VTS Kit ZIP builder, and rig inspector."""

from __future__ import annotations

from collections import OrderedDict
import io
import json
import struct
import zipfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from PIL import Image

from ..config import settings

router = APIRouter(tags=["export-pipeline"])

_EXPORT_CACHE_MAX = 8
_export_cache: OrderedDict[tuple[str, str, int], bytes] = OrderedDict()


def _cache_get(key: tuple[str, str, int]) -> bytes | None:
    val = _export_cache.get(key)
    if val is not None:
        _export_cache.move_to_end(key)
    return val


def _cache_set(key: tuple[str, str, int], data: bytes) -> None:
    _export_cache[key] = data
    _export_cache.move_to_end(key)
    while len(_export_cache) > _EXPORT_CACHE_MAX:
        _export_cache.popitem(last=False)


def _resolve_character_dir(char_id: str) -> Path:
    if char_id == "langcore":
        char_dir = settings.project_root / "static" / "model"
    elif settings.extra_characters_dir:
        char_dir = (settings.extra_characters_dir / char_id).resolve()
        if not str(char_dir).startswith(str(settings.extra_characters_dir)):
            raise HTTPException(status_code=400, detail="Invalid character id")
    else:
        raise HTTPException(status_code=404, detail="Character not found")

    if not char_dir.is_dir():
        raise HTTPException(status_code=404, detail=f"Character directory not found for {char_id}")
    return char_dir


def _resolve_part_file(char_dir: Path, src: str) -> Path | None:
    rel = src.replace("\\", "/").lstrip("./")
    if "parts/" in rel:
        rel = rel[rel.index("parts/") :]
    candidate = (char_dir / rel).resolve()
    if str(candidate).startswith(str(char_dir.resolve())) and candidate.is_file():
        return candidate
    return None


def build_psd_bytes(canvas_w: int, canvas_h: int, layers: list[tuple[str, int, int, Image.Image]]) -> bytes:
    """Write a standards-compliant 8-bit RGBA Adobe Photoshop PSD (8BPS) in pure Python.

    Each layer is stored as an uncompressed 4-channel (A, R, G, B) layer positioned at its exact
    bounding box (x, y, w, h) — fast, lossless, and directly importable into Live2D Cubism Editor.
    """
    out = io.BytesIO()

    # 1. File Header Section (26 bytes)
    out.write(b"8BPS")
    out.write(struct.pack(">H", 1))  # Version 1 (PSD)
    out.write(b"\x00" * 6)  # Reserved
    out.write(struct.pack(">H", 4))  # Channels: RGBA
    out.write(struct.pack(">II", canvas_h, canvas_w))  # Height, Width
    out.write(struct.pack(">H", 8))  # Depth: 8 bits per channel
    out.write(struct.pack(">H", 3))  # Color Mode: RGB

    # 2. Color Mode Data Section (empty)
    out.write(struct.pack(">I", 0))

    # 3. Image Resources Section (empty)
    out.write(struct.pack(">I", 0))

    # 4. Layer and Mask Information Section
    layer_info = io.BytesIO()
    layer_info.write(struct.pack(">h", len(layers)))

    channel_blobs: list[bytes] = []

    for name, x, y, img in layers:
        rgba = img.convert("RGBA")
        w, h = rgba.size
        top, left, bottom, right = y, x, y + h, x + w

        # Split channels in order: Alpha (-1), Red (0), Green (1), Blue (2)
        r_band, g_band, b_band, a_band = rgba.split()
        chan_data = [
            (-1, a_band.tobytes()),
            (0, r_band.tobytes()),
            (1, g_band.tobytes()),
            (2, b_band.tobytes()),
        ]

        layer_info.write(struct.pack(">iiii", top, left, bottom, right))
        layer_info.write(struct.pack(">H", 4))  # 4 channels
        for chan_id, raw_bytes in chan_data:
            # 2-byte compression header (0 = raw) + raw bytes
            layer_info.write(struct.pack(">hI", chan_id, 2 + len(raw_bytes)))
            channel_blobs.append(struct.pack(">H", 0) + raw_bytes)

        layer_info.write(b"8BIM")  # Blend mode signature
        layer_info.write(b"norm")  # Normal blend
        layer_info.write(struct.pack(">BBBB", 255, 0, 0, 0))  # Opacity, clipping, flags, filler

        # Extra data field: layer mask (0), blending ranges (0), Pascal layer name (padded to 4)
        name_bytes = name.encode("ascii", errors="replace")[:255]
        pascal = bytes([len(name_bytes)]) + name_bytes
        pad_len = (4 - (len(pascal) % 4)) % 4
        pascal_padded = pascal + (b"\x00" * pad_len)

        extra = struct.pack(">II", 0, 0) + pascal_padded
        layer_info.write(struct.pack(">I", len(extra)))
        layer_info.write(extra)

    for blob in channel_blobs:
        layer_info.write(blob)

    layer_info_bytes = layer_info.getvalue()
    if len(layer_info_bytes) % 2 == 1:
        layer_info_bytes += b"\x00"

    layer_mask_section = io.BytesIO()
    layer_mask_section.write(struct.pack(">I", len(layer_info_bytes)))
    layer_mask_section.write(layer_info_bytes)
    layer_mask_section.write(struct.pack(">I", 0))  # Global layer mask info

    lm_bytes = layer_mask_section.getvalue()
    out.write(struct.pack(">I", len(lm_bytes)))
    out.write(lm_bytes)

    # 5. Composite Image Data Section (merged RGBA preview, raw)
    composite = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    for _name, x, y, img in layers:
        rgba = img.convert("RGBA")
        lw, lh = rgba.size
        src_x0 = max(0, -x)
        src_y0 = max(0, -y)
        dst_x0 = max(0, x)
        dst_y0 = max(0, y)
        copy_w = min(lw - src_x0, canvas_w - dst_x0)
        copy_h = min(lh - src_y0, canvas_h - dst_y0)
        if copy_w <= 0 or copy_h <= 0:
            continue
        cropped = rgba.crop((src_x0, src_y0, src_x0 + copy_w, src_y0 + copy_h))
        composite.alpha_composite(cropped, dest=(dst_x0, dst_y0))
    cr, cg, cb, ca = composite.split()
    out.write(struct.pack(">H", 0))  # Compression: Raw
    out.write(cr.tobytes())
    out.write(cg.tobytes())
    out.write(cb.tobytes())
    out.write(ca.tobytes())

    return out.getvalue()


def _load_rig_layers(char_dir: Path) -> tuple[dict[str, Any], int, int, list[tuple[str, int, int, Image.Image]]]:
    rig_path = char_dir / "rig.json"
    if not rig_path.is_file():
        raise HTTPException(status_code=404, detail="rig.json not found")
    rig = json.loads(rig_path.read_text(encoding="utf-8"))
    cw = int(rig.get("canvasWidth", 1024))
    ch = int(rig.get("canvasHeight", 1024))
    parts = sorted(rig.get("parts", []), key=lambda p: float(p.get("zIndex", 0)))

    layers: list[tuple[str, int, int, Image.Image]] = []
    for part in parts:
        part_file = _resolve_part_file(char_dir, str(part.get("src", "")))
        if not part_file:
            continue
        bounds = part.get("bounds") or {}
        x = int(round(float(bounds.get("x", 0))))
        y = int(round(float(bounds.get("y", 0))))
        name = str(part.get("id", part_file.stem))
        with Image.open(part_file) as im:
            layers.append((name, x, y, im.convert("RGBA").copy()))

    return rig, cw, ch, layers


@router.get("/api/rig/inspect/{char_id}")
async def inspect_rig(char_id: str) -> dict[str, Any]:
    """Validate and summarize a character rig's layer geometry and missing files."""
    char_dir = _resolve_character_dir(char_id)
    rig_path = char_dir / "rig.json"
    if not rig_path.is_file():
        raise HTTPException(status_code=404, detail="rig.json not found")
    rig = json.loads(rig_path.read_text(encoding="utf-8"))
    parts = rig.get("parts", [])
    missing: list[str] = []
    groups: dict[str, int] = {}
    for p in parts:
        g = str(p.get("group", "unknown"))
        groups[g] = groups.get(g, 0) + 1
        if _resolve_part_file(char_dir, str(p.get("src", ""))) is None:
            missing.append(str(p.get("id", "unknown")))

    return {
        "ok": True,
        "charId": char_id,
        "modelName": rig.get("modelName", char_id),
        "schema": rig.get("schema", 1),
        "canvasWidth": rig.get("canvasWidth"),
        "canvasHeight": rig.get("canvasHeight"),
        "partCount": len(parts),
        "groups": groups,
        "missingParts": missing,
        "hasHead9Axis": bool(rig.get("head9Axis")),
        "hasBust": bool(rig.get("bust")),
    }


@router.get("/api/export/psd/{char_id}")
async def export_character_psd(char_id: str) -> StreamingResponse:
    """Generate a layered RGBA .psd file directly in Python for Live2D Cubism Editor (cached by rig mtime)."""
    char_dir = _resolve_character_dir(char_id)
    rig_path = char_dir / "rig.json"
    mtime = rig_path.stat().st_mtime_ns if rig_path.is_file() else 0
    cache_key = (char_id, "psd", mtime)
    psd_bytes = _cache_get(cache_key)
    if psd_bytes is None:
        _rig, cw, ch, layers = _load_rig_layers(char_dir)
        psd_bytes = build_psd_bytes(cw, ch, layers)
        _cache_set(cache_key, psd_bytes)
    return StreamingResponse(
        io.BytesIO(psd_bytes),
        media_type="image/vnd.adobe.photoshop",
        headers={"Content-Disposition": f'attachment; filename="{char_id}-live2d.psd"'},
    )


@router.get("/api/export/cubism-kit/{char_id}")
async def export_cubism_kit(char_id: str) -> StreamingResponse:
    """Export a complete Cubism / VTube Studio kit ZIP (layered PSD + rig.json + PNG parts + guide)."""
    char_dir = _resolve_character_dir(char_id)
    rig_path = char_dir / "rig.json"
    mtime = rig_path.stat().st_mtime_ns if rig_path.is_file() else 0
    cache_key = (char_id, "cubism-kit", mtime)
    zip_bytes = _cache_get(cache_key)
    if zip_bytes is None:
        rig, cw, ch, layers = _load_rig_layers(char_dir)
        psd_key = (char_id, "psd", mtime)
        psd_bytes = _cache_get(psd_key)
        if psd_bytes is None:
            psd_bytes = build_psd_bytes(cw, ch, layers)
            _cache_set(psd_key, psd_bytes)

        guide = f"""# {rig.get('modelName', char_id)} — Live2D Cubism & VTube Studio Kit

Generated by Yuki Studio FastAPI Export Pipeline.

## Contents
- `{char_id}-live2d.psd` — Layered RGBA Photoshop PSD ({cw}x{ch}, {len(layers)} layers in exact draw order)
- `rig.json` — Normalized rig manifest with pivots, bounds, and clip masks
- `parts/*.png` — Individual transparent RGBA layer textures

## Next Steps in Live2D Cubism Editor
1. Drag `{char_id}-live2d.psd` into Live2D Cubism Editor.
2. Auto-generate ArtMeshes and bind clipping masks (`clipBy` fields in `rig.json`).
3. Export `.moc3` + `.model3.json` for VTube Studio.
"""

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(f"{char_id}-cubism-kit/{char_id}-live2d.psd", psd_bytes)
            zf.writestr(f"{char_id}-cubism-kit/README.md", guide)
            for file_path in sorted(char_dir.rglob("*")):
                if file_path.is_file():
                    zf.write(
                        file_path,
                        arcname=f"{char_id}-cubism-kit/{file_path.relative_to(char_dir).as_posix()}",
                    )
            license_file = settings.project_root / "LICENSE"
            if license_file.is_file():
                zf.write(license_file, arcname=f"{char_id}-cubism-kit/LICENSE.txt")

        zip_bytes = buf.getvalue()
        _cache_set(cache_key, zip_bytes)

    return StreamingResponse(
        io.BytesIO(zip_bytes),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{char_id}-cubism-kit.zip"'},
    )
