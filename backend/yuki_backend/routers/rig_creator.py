"""FastAPI In-Browser Rig Creator: upload RGBA PNG layers -> auto-trim bounds -> live schema-2 rig."""

from __future__ import annotations

import io
import json
import re
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from PIL import Image

from ..config import settings

router = APIRouter(tags=["rig-creator"])

_SAFE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,39}$")


def custom_rigs_root() -> Path:
    root = settings.exports_dir / "custom-rigs"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _infer_part_meta(stem: str, idx: int) -> tuple[str, int]:
    low = stem.lower()
    if "back" in low and "hair" in low:
        return "hair", 5 + idx
    if "body" in low or "torso" in low or "dress" in low or "skirt" in low or "arm" in low:
        return "body", 15 + idx
    if "neck" in low:
        return "head", 20 + idx
    if "face" in low or "head" in low:
        return "head", 30 + idx
    if "mouth" in low or "lip" in low or "nose" in low or "cheek" in low:
        return "face", 40 + idx
    if "eye" in low or "iris" in low or "lash" in low or "brow" in low:
        return "face", 50 + idx
    if "bang" in low or "hair" in low or "ahoge" in low:
        return "hair", 65 + idx
    return "accessory", 75 + idx


@router.post("/api/rig/create")
async def create_custom_rig(
    name: str = Form(...),
    char_id: str = Form(...),
    accent: str = Form("#38bdf8"),
    files: list[UploadFile] = File(...),
) -> dict[str, Any]:
    """Create a live schema-2 Live2D rig from uploaded transparent RGBA PNG layers."""
    cid = re.sub(r"[^a-z0-9_-]", "-", char_id.strip().lower()).strip("-_")
    if not _SAFE_ID_RE.match(cid):
        raise HTTPException(status_code=400, detail="Character ID must be 2-40 lowercase alphanumeric chars")
    if not files:
        raise HTTPException(status_code=400, detail="Upload at least one PNG layer")

    dest_dir = custom_rigs_root() / cid
    parts_dir = dest_dir / "parts"
    parts_dir.mkdir(parents=True, exist_ok=True)

    decoded: list[tuple[str, Image.Image]] = []
    max_w, max_h = 0, 0
    for f in files:
        raw_bytes = await f.read()
        try:
            im = Image.open(io.BytesIO(raw_bytes)).convert("RGBA")
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid image {f.filename}: {exc}") from exc
        stem = Path(f.filename or f"layer_{len(decoded)}").stem
        decoded.append((stem, im))
        max_w = max(max_w, im.width)
        max_h = max(max_h, im.height)

    canvas_w = max(256, max_w)
    canvas_h = max(256, max_h)

    parts_meta: list[dict[str, Any]] = []
    for idx, (stem, im) in enumerate(decoded):
        part_id = re.sub(r"[^a-zA-Z0-9_-]", "_", stem) or f"part_{idx}"
        bbox = im.getbbox()
        if bbox is None:
            continue
        x0, y0, x1, y1 = bbox
        cropped = im.crop(bbox)
        out_name = f"{part_id}.png"
        cropped.save(parts_dir / out_name, format="PNG")

        group, z_index = _infer_part_meta(part_id, idx)
        w = x1 - x0
        h = y1 - y0
        parts_meta.append(
            {
                "id": part_id,
                "name": stem.replace("_", " ").title(),
                "nameZh": stem,
                "group": group,
                "src": f"parts/{out_name}",
                "zIndex": z_index,
                "pivot": [round(x0 + w * 0.5, 1), round(y0 + h * 0.5, 1)],
                "bounds": {"x": x0, "y": y0, "w": w, "h": h},
                "meshCols": 10,
                "meshRows": 10,
                "visible": True,
                "opacity": 1.0,
            }
        )

    if not parts_meta:
        raise HTTPException(status_code=400, detail="All uploaded layers were completely transparent")

    parts_meta.sort(key=lambda p: p["zIndex"])

    rig_json = {
        "schema": 2,
        "modelName": name.strip() or cid,
        "version": "1.0.0",
        "canvasWidth": canvas_w,
        "canvasHeight": canvas_h,
        "headPivot": [round(canvas_w * 0.5, 1), round(canvas_h * 0.36, 1)],
        "neckPivot": [round(canvas_w * 0.5, 1), round(canvas_h * 0.42, 1)],
        "eyeLCenter": [round(canvas_w * 0.42, 1), round(canvas_h * 0.28, 1)],
        "eyeRCenter": [round(canvas_w * 0.58, 1), round(canvas_h * 0.28, 1)],
        "mouthCenter": [round(canvas_w * 0.5, 1), round(canvas_h * 0.34, 1)],
        "parts": parts_meta,
    }
    (dest_dir / "rig.json").write_text(json.dumps(rig_json, indent=2), encoding="utf-8")

    display_name = name.strip() or cid
    pack_json = {
        "schema": 1,
        "id": cid,
        "order": 900,
        "accent": accent if re.match(r"^#[0-9a-fA-F]{6}$", accent) else "#38bdf8",
        "assetBase": f"/api/assets/custom-rigs/{cid}",
        "rig": "rig.json",
        "avatar": {"candidates": [parts_meta[-1]["src"]], "badgeStyle": "portrait"},
        "render": {"bangsShadow": {"alpha": 0.18, "offsetY": 8}},
        "props": [],
        "license": "Custom User Asset",
        "i18n": {
            "en": {
                "name": display_name,
                "studioTitle": f"{display_name} — Yuki Studio",
                "tagline": "Custom Rig",
                "featureHint": f"{len(parts_meta)} RGBA layers",
                "keywords": f"{cid} custom",
            },
            "zh-CN": {
                "name": display_name,
                "studioTitle": f"{display_name} — Yuki Studio",
                "tagline": "自定义角色",
                "featureHint": f"{len(parts_meta)} 层 RGBA",
                "keywords": f"{cid} custom",
            },
        },
    }
    (dest_dir / "pack.json").write_text(json.dumps(pack_json, indent=2), encoding="utf-8")

    return {"ok": True, "id": cid, "partCount": len(parts_meta), "pack": pack_json}


@router.get("/api/assets/custom-rigs/{asset_path:path}")
async def serve_custom_rig_asset(asset_path: str) -> FileResponse:
    base = custom_rigs_root().resolve()
    resolved = (base / asset_path).resolve()
    if not str(resolved).startswith(str(base)) or not resolved.is_file():
        raise HTTPException(status_code=404, detail="Custom rig asset not found")
    return FileResponse(resolved, headers={"Cache-Control": "no-cache"})
