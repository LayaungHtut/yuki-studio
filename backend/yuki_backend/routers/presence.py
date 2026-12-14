"""Presence counter (/api/presence) and GitHub ref resolver (/api/github-ref)."""

from __future__ import annotations

import re
import time
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException, Query, Request

router = APIRouter(tags=["presence"])

PRESENCE_TTL_MS = 45_000
GITHUB_REF_TTL_SEC = 180
_sessions: dict[str, int] = {}
_github_cache: dict[str, tuple[float, dict[str, Any]]] = {}

_OWNER_REPO_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
_REF_RE = re.compile(r"^[A-Za-z0-9._/@-]{1,200}$")


def _touch_presence(session_id: str) -> int:
    now = int(time.time() * 1000)
    expired = [sid for sid, ts in _sessions.items() if now - ts > PRESENCE_TTL_MS]
    for sid in expired:
        _sessions.pop(sid, None)
    if session_id:
        _sessions[session_id[:64]] = now
    return max(1, len(_sessions))


@router.get("/api/presence")
@router.post("/api/presence")
async def api_presence(request: Request) -> dict[str, int]:
    session_id = ""
    if request.method == "POST":
        try:
            body = await request.json()
            if isinstance(body, dict) and isinstance(body.get("id"), str):
                session_id = body["id"]
        except Exception:
            pass
    return {"count": _touch_presence(session_id)}


@router.get("/api/github-ref")
async def api_github_ref(
    owner: str = Query(...),
    repo: str = Query(...),
    ref: str = Query("main"),
) -> dict[str, Any]:
    if not _OWNER_REPO_RE.match(owner) or not _OWNER_REPO_RE.match(repo) or not _REF_RE.match(ref):
        raise HTTPException(status_code=400, detail="Invalid owner, repo, or ref")

    cache_key = f"{owner}/{repo}@{ref}"
    now = time.time()
    cached = _github_cache.get(cache_key)
    if cached and now < cached[0]:
        return cached[1]

    url = f"https://api.github.com/repos/{owner}/{repo}/commits/{ref}"
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(
            url,
            headers={
                "Accept": "application/vnd.github.sha",
                "User-Agent": "yuki-studio-backend/0.1",
            },
        )
    if resp.status_code != 200:
        raise HTTPException(status_code=502, detail=f"GitHub ref lookup failed ({resp.status_code})")

    sha = resp.text.strip()
    result = {"owner": owner, "repo": repo, "ref": ref, "sha": sha}
    _github_cache[cache_key] = (now + GITHUB_REF_TTL_SEC, result)
    return result
