"""Configuration for the Yuki Studio FastAPI backend."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    project_root: Path
    extra_characters_dir: Path | None
    extra_packs_dir: Path | None
    exports_dir: Path
    audio_dir: Path
    allow_lan: bool


def load_settings() -> Settings:
    backend_root = Path(__file__).resolve().parent.parent
    project_root = backend_root.parent

    # Default fallback to sibling langcore-live2d-studio/public/characters if present
    default_sibling = project_root.parent / "langcore-live2d-studio"
    env_chars = os.environ.get("YUKI_EXTRA_CHARACTERS_DIR")
    if env_chars:
        extra_chars: Path | None = Path(env_chars).resolve()
    elif (default_sibling / "public" / "characters").is_dir():
        extra_chars = (default_sibling / "public" / "characters").resolve()
    else:
        extra_chars = None

    env_packs = os.environ.get("YUKI_EXTRA_PACKS_DIR")
    if env_packs:
        extra_packs: Path | None = Path(env_packs).resolve()
    elif (default_sibling / "src" / "characters").is_dir():
        extra_packs = (default_sibling / "src" / "characters").resolve()
    else:
        extra_packs = None

    exports_dir = Path(os.environ.get("YUKI_EXPORTS_DIR", str(project_root / "exports"))).resolve()
    audio_dir = Path(os.environ.get("YUKI_AUDIO_DIR", str(project_root / "exports" / "audio"))).resolve()

    return Settings(
        host=os.environ.get("YUKI_BACKEND_HOST", "127.0.0.1"),
        port=int(os.environ.get("YUKI_BACKEND_PORT", "8000")),
        project_root=project_root,
        extra_characters_dir=extra_chars,
        extra_packs_dir=extra_packs,
        exports_dir=exports_dir,
        audio_dir=audio_dir,
        allow_lan=os.environ.get("YUKI_ALLOW_LAN", "0") == "1",
    )


settings = load_settings()
