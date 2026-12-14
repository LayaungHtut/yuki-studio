"""FastAPI In-Browser Rig Creator & Visual Rig Editor.

- POST /api/rig/create: upload transparent PNG layers (or a single flat image with auto-bg removal)
  -> Pillow auto-trims bounds, detects exact eye/mouth/face/neck landmarks from layer centroids,
  and writes schema-2 rig.json + pack.json.
- PUT /api/rig/update/{char_id}: persist visual pivot, zIndex, bounds, clipBy, and anchor edits.
"""

from __future__ import annotations

import io
import json
import re
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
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


def _auto_remove_solid_bg(im: Image.Image, tolerance: int = 28) -> Image.Image:
    """If an uploaded image is opaque (no alpha transparency), remove corner-matched solid background."""
    rgba = im.convert("RGBA")
    alpha = rgba.getchannel("A")
    lo, _hi = alpha.getextrema()
    if lo < 245:
        return rgba  # Already has transparency

    w, h = rgba.size
    px = rgba.load()
    if px is None:
        return rgba
    corners = [px[0, 0], px[w - 1, 0], px[0, h - 1], px[w - 1, h - 1]]
    bg_r = sum(c[0] for c in corners) // 4
    bg_g = sum(c[1] for c in corners) // 4
    bg_b = sum(c[2] for c in corners) // 4

    out = rgba.copy()
    opx = out.load()
    if opx is None:
        return rgba
    for y in range(h):
        for x in range(w):
            r, g, b, a = opx[x, y]
            if abs(r - bg_r) <= tolerance and abs(g - bg_g) <= tolerance and abs(b - bg_b) <= tolerance:
                opx[x, y] = (r, g, b, 0)
    return out


def _detect_smart_landmarks(parts_meta: list[dict[str, Any]], canvas_w: int, canvas_h: int) -> dict[str, list[float]]:
    """Compute exact head/neck/eye/mouth anchors from uploaded layer bounding boxes when present."""
    face_box: dict[str, int] | None = None
    neck_box: dict[str, int] | None = None
    eye_l_box: dict[str, int] | None = None
    eye_r_box: dict[str, int] | None = None
    mouth_box: dict[str, int] | None = None

    for p in parts_meta:
        low = str(p["id"]).lower()
        b = p["bounds"]
        if ("face" in low or low == "head") and face_box is None:
            face_box = b
        elif "neck" in low and neck_box is None:
            neck_box = b
        elif ("eye_l" in low or "left_eye" in low or "eyel" in low) and eye_l_box is None:
            eye_l_box = b
        elif ("eye_r" in low or "right_eye" in low or "eyer" in low) and eye_r_box is None:
            eye_r_box = b
        elif "mouth" in low and mouth_box is None:
            mouth_box = b

    def center(b: dict[str, int]) -> list[float]:
        return [round(b["x"] + b["w"] * 0.5, 1), round(b["y"] + b["h"] * 0.5, 1)]

    if face_box:
        fx, fy, fw, fh = face_box["x"], face_box["y"], face_box["w"], face_box["h"]
        head_pivot = [round(fx + fw * 0.5, 1), round(fy + fh * 0.85, 1)]
        neck_pivot = center(neck_box) if neck_box else [round(fx + fw * 0.5, 1), round(fy + fh * 1.04, 1)]
        eye_l = center(eye_l_box) if eye_l_box else [round(fx + fw * 0.34, 1), round(fy + fh * 0.46, 1)]
        eye_r = center(eye_r_box) if eye_r_box else [round(fx + fw * 0.66, 1), round(fy + fh * 0.46, 1)]
        mouth = center(mouth_box) if mouth_box else [round(fx + fw * 0.5, 1), round(fy + fh * 0.74, 1)]
    else:
        head_pivot = [round(canvas_w * 0.5, 1), round(canvas_h * 0.36, 1)]
        neck_pivot = center(neck_box) if neck_box else [round(canvas_w * 0.5, 1), round(canvas_h * 0.42, 1)]
        eye_l = center(eye_l_box) if eye_l_box else [round(canvas_w * 0.42, 1), round(canvas_h * 0.28, 1)]
        eye_r = center(eye_r_box) if eye_r_box else [round(canvas_w * 0.58, 1), round(canvas_h * 0.28, 1)]
        mouth = center(mouth_box) if mouth_box else [round(canvas_w * 0.5, 1), round(canvas_h * 0.34, 1)]

    return {
        "headPivot": head_pivot,
        "neckPivot": neck_pivot,
        "eyeLCenter": eye_l,
        "eyeRCenter": eye_r,
        "mouthCenter": mouth,
    }


@router.post("/api/rig/create")
async def create_custom_rig(
    name: str = Form(...),
    char_id: str = Form(...),
    accent: str = Form("#38bdf8"),
    auto_remove_bg: bool = Form(True),
    files: list[UploadFile] = File(...),
) -> dict[str, Any]:
    """Create a live schema-2 Live2D rig from uploaded PNG layers (with smart landmark detection)."""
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
        if auto_remove_bg:
            im = _auto_remove_solid_bg(im)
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
    landmarks = _detect_smart_landmarks(parts_meta, canvas_w, canvas_h)

    rig_json = {
        "schema": 2,
        "modelName": name.strip() or cid,
        "version": "1.0.0",
        "canvasWidth": canvas_w,
        "canvasHeight": canvas_h,
        **landmarks,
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

    return {"ok": True, "id": cid, "partCount": len(parts_meta), "landmarks": landmarks, "pack": pack_json}


@router.put("/api/rig/update/{char_id}")
async def update_custom_rig(char_id: str, request: Request) -> dict[str, Any]:
    """Persist visual pivot, bounds, zIndex, and clipBy edits for a custom rig."""
    cid = re.sub(r"[^a-z0-9_-]", "-", char_id.strip().lower()).strip("-_")
    dest_dir = (custom_rigs_root() / cid).resolve()
    rig_path = dest_dir / "rig.json"
    if not str(dest_dir).startswith(str(custom_rigs_root().resolve())) or not rig_path.is_file():
        raise HTTPException(status_code=404, detail=f"Editable custom rig '{cid}' not found")

    patch = await request.json()
    rig = json.loads(rig_path.read_text(encoding="utf-8"))

    for anchor_key in ("headPivot", "neckPivot", "eyeLCenter", "eyeRCenter", "mouthCenter"):
        if isinstance(patch.get(anchor_key), list) and len(patch[anchor_key]) == 2:
            rig[anchor_key] = [float(patch[anchor_key][0]), float(patch[anchor_key][1])]

    if isinstance(patch.get("parts"), list):
        by_id = {str(p["id"]): p for p in rig.get("parts", [])}
        for p_patch in patch["parts"]:
            pid = str(p_patch.get("id", ""))
            if pid not in by_id:
                continue
            target = by_id[pid]
            if isinstance(p_patch.get("pivot"), list) and len(p_patch["pivot"]) == 2:
                target["pivot"] = [float(p_patch["pivot"][0]), float(p_patch["pivot"][1])]
            if isinstance(p_patch.get("zIndex"), (int, float)):
                target["zIndex"] = float(p_patch["zIndex"])
            if isinstance(p_patch.get("bounds"), dict):
                b = p_patch["bounds"]
                target["bounds"] = {
                    "x": float(b.get("x", target["bounds"]["x"])),
                    "y": float(b.get("y", target["bounds"]["y"])),
                    "w": max(1.0, float(b.get("w", target["bounds"]["w"]))),
                    "h": max(1.0, float(b.get("h", target["bounds"]["h"]))),
                }
            if "clipBy" in p_patch:
                if p_patch["clipBy"]:
                    target["clipBy"] = str(p_patch["clipBy"])
                else:
                    target.pop("clipBy", None)

    rig_path.write_text(json.dumps(rig, indent=2), encoding="utf-8")
    return {"ok": True, "id": cid, "partCount": len(rig.get("parts", []))}


@router.get("/api/assets/custom-rigs/{asset_path:path}")
async def serve_custom_rig_asset(asset_path: str) -> FileResponse:
    base = custom_rigs_root().resolve()
    resolved = (base / asset_path).resolve()
    if not str(resolved).startswith(str(base)) or not resolved.is_file():
        raise HTTPException(status_code=404, detail="Custom rig asset not found")
    return FileResponse(resolved, headers={"Cache-Control": "no-cache"})
