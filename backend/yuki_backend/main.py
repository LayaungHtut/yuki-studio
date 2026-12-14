"""Yuki Studio FastAPI application entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .routers import (
    agent_driver,
    characters,
    export_pipeline,
    iphone_bridge,
    obs_bridge,
    osc_bridge,
    pet_bridge,
    presence,
    rig_creator,
    vtuber_ai,
    workspace_store,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.exports_dir.mkdir(parents=True, exist_ok=True)
    settings.audio_dir.mkdir(parents=True, exist_ok=True)
    yield
    iphone_bridge.iphone_bridge.close()
    osc_bridge.osc_hub.stop()


app = FastAPI(
    title="Yuki Studio Backend",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(agent_driver.router)
app.include_router(obs_bridge.router)
app.include_router(iphone_bridge.router)
app.include_router(presence.router)
app.include_router(characters.router)
app.include_router(export_pipeline.router)
app.include_router(pet_bridge.router)
app.include_router(rig_creator.router)
app.include_router(vtuber_ai.router)
app.include_router(osc_bridge.router)
app.include_router(workspace_store.router)


@app.get("/api/health")
async def health() -> dict[str, object]:
    return {
        "ok": True,
        "service": "yuki-studio-backend",
        "extraCharactersDir": str(settings.extra_characters_dir) if settings.extra_characters_dir else None,
        "extraPacksDir": str(settings.extra_packs_dir) if settings.extra_packs_dir else None,
    }


def run() -> None:
    import uvicorn

    uvicorn.run(
        "yuki_backend.main:app",
        host=settings.host,
        port=settings.port,
        reload=False,
    )


if __name__ == "__main__":
    run()
