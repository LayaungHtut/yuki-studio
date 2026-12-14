"""Character pack catalog, on-demand asset serving, and fast ZIP rig export."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, StreamingResponse

from ..config import settings

router = APIRouter(tags=["characters"])


def _load_extra_packs() -> list[dict[str, Any]]:
    packs_dir = settings.extra_packs_dir
    if not packs_dir or not packs_dir.is_dir():
        return []
    packs: list[dict[str, Any]] = []
    for pack_file in sorted(packs_dir.glob("*/pack.json")):
        try:
            raw = json.loads(pack_file.read_text(encoding="utf-8"))
            if not isinstance(raw, dict) or raw.get("disabled"):
                continue
            # Rewrite assetBase to point through our backend proxy when it targets ./characters/
            asset_base = str(raw.get("assetBase", ""))
            if asset_base.startswith("./characters/"):
                raw["assetBase"] = "/api/assets/characters/" + asset_base.removeprefix("./characters/").strip("/")
            elif asset_base.startswith("./model"):
                raw["assetBase"] = "/model"
            packs.append(raw)
        except Exception:
            continue
    packs.sort(key=lambda p: (int(p.get("order", 999)), str(p.get("id", ""))))
    return packs


def _load_custom_packs() -> list[dict[str, Any]]:
    custom_dir = settings.exports_dir / "custom-rigs"
    if not custom_dir.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for pack_file in sorted(custom_dir.glob("*/pack.json")):
        try:
            raw = json.loads(pack_file.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                out.append(raw)
        except Exception:
            continue
    return out


@router.get("/api/characters")
async def list_characters() -> dict[str, Any]:
    """Return discovered character packs (with langcore default + extra packs + custom rigs)."""
    packs = _load_extra_packs() + _load_custom_packs()
    return {
        "ok": True,
        "count": len(packs),
        "extraAssetsAvailable": bool(settings.extra_characters_dir and settings.extra_characters_dir.is_dir()),
        "packs": packs,
    }


@router.get("/api/assets/characters/{asset_path:path}")
async def serve_character_asset(asset_path: str) -> FileResponse:
    base = settings.extra_characters_dir
    if not base or not base.is_dir():
        raise HTTPException(status_code=404, detail="Extra character assets directory not configured")
    resolved = (base / asset_path).resolve()
    if not str(resolved).startswith(str(base)) or not resolved.is_file():
        raise HTTPException(status_code=404, detail="Character asset not found")
    return FileResponse(resolved, headers={"Cache-Control": "public, max-age=3600"})


@router.get("/api/export/character-zip/{char_id}")
async def export_character_zip(char_id: str) -> StreamingResponse:
    """Bundle a character's rig.json and RGBA parts into a downloadable ZIP in memory."""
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

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(char_dir.rglob("*")):
            if file_path.is_file():
                zf.write(file_path, arcname=f"{char_id}/{file_path.relative_to(char_dir).as_posix()}")
    buf.seek(0)

    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{char_id}-rig.zip"'},
    )
