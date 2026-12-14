"""Milestone 5C: Zero-Config SQLite Workspace Persistence (/api/workspace/{collection})."""

from __future__ import annotations

import json
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from ..config import settings

router = APIRouter(tags=["workspace-store"])

ALLOWED_COLLECTIONS = {"presets", "sar_cards", "scenes", "timelines"}


def _db_path() -> Path:
    settings.exports_dir.mkdir(parents=True, exist_ok=True)
    return settings.exports_dir / "yuki_workspace.db"


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(_db_path()))
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS workspace_items (
            id TEXT PRIMARY KEY,
            collection TEXT NOT NULL,
            name TEXT NOT NULL,
            payload TEXT NOT NULL,
            updated_at INTEGER NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_workspace_collection ON workspace_items (collection, updated_at DESC)"
    )
    return conn


def _validate_collection(collection: str) -> str:
    if collection not in ALLOWED_COLLECTIONS:
        raise HTTPException(status_code=400, detail=f"Unknown collection: {collection}")
    return collection


@router.get("/api/workspace/{collection}")
async def list_workspace_items(collection: str) -> dict[str, Any]:
    col = _validate_collection(collection)
    with _connect() as conn:
        rows = conn.execute(
            "SELECT id, name, payload, updated_at FROM workspace_items WHERE collection = ? ORDER BY updated_at DESC",
            (col,),
        ).fetchall()
    items = [
        {"id": r[0], "name": r[1], "payload": json.loads(r[2]), "updatedAt": r[3]}
        for r in rows
    ]
    return {"ok": True, "collection": col, "items": items}


@router.post("/api/workspace/{collection}")
async def upsert_workspace_item(collection: str, request: Request) -> dict[str, Any]:
    col = _validate_collection(collection)
    body = await request.json()
    item_id = str(body.get("id") or f"{col}-{uuid.uuid4().hex[:10]}")
    name = str(body.get("name") or "Untitled").strip()[:120]
    payload = body.get("payload", {})
    now_ms = int(time.time() * 1000)
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO workspace_items (id, collection, name, payload, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                name = excluded.name,
                payload = excluded.payload,
                updated_at = excluded.updated_at
            """,
            (item_id, col, name, json.dumps(payload), now_ms),
        )
        conn.commit()
    return {"ok": True, "item": {"id": item_id, "name": name, "payload": payload, "updatedAt": now_ms}}


@router.delete("/api/workspace/{collection}/{item_id}")
async def delete_workspace_item(collection: str, item_id: str) -> dict[str, Any]:
    col = _validate_collection(collection)
    with _connect() as conn:
        cur = conn.execute(
            "DELETE FROM workspace_items WHERE collection = ? AND id = ?",
            (col, item_id),
        )
        conn.commit()
    return {"ok": True, "deleted": cur.rowcount > 0}
