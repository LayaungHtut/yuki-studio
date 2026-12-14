"""Milestone 4: AI VTuber Brain & Stream Chat Bridge (/api/ai/*)."""

from __future__ import annotations

import os
import re
import uuid
from typing import Any

import httpx
from fastapi import APIRouter, Request

from . import agent_driver

router = APIRouter(tags=["vtuber-ai"])

_EMOTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("happy", re.compile(r"\b(happy|yay|awesome|love|great|thanks|thank|nice|haha|lol|welcome|hi|hello)\b|[!！😊😄✨]", re.I)),
    ("surprised", re.compile(r"\b(wow|whoa|omg|what|really|no way|insane|amazing)\b|[?!！？😮😲]", re.I)),
    ("amused", re.compile(r"\b(wink|hehe|tease|cute|funny|joke|meme|prank)\b|[😉😜]", re.I)),
    ("shy", re.compile(r"\b(blush|shy|embarrass|crush|pretty|beautiful|baka)\b|[😳💕]", re.I)),
    ("focused", re.compile(r"\b(code|debug|think|analyze|explain|how|why|math|build|fix)\b", re.I)),
    ("sleepy", re.compile(r"\b(tired|sleep|night|yawn|zzz|nap|exhausted)\b|[😴]", re.I)),
    ("smug", re.compile(r"\b(easy|ez|genius|pro|smug|obviously|naturally)\b|[😏]", re.I)),
]


def infer_expression(text: str) -> str:
    for expr, pat in _EMOTION_PATTERNS:
        if pat.search(text):
            return expr
    return "happy"


def build_gesture_keyframes(expression: str) -> list[dict[str, Any]]:
    if expression == "surprised":
        return [
            {"t": 0.0, "ease": "easeOut", "params": {"ParamAngleY": 8, "ParamBodyPosY": 0.25}},
            {"t": 0.45, "ease": "easeInOut", "params": {"ParamAngleY": 2, "ParamAngleZ": 6, "ParamBodyPosY": 0.05}},
            {"t": 1.4, "ease": "easeOut", "params": {"ParamAngleY": 0, "ParamAngleZ": 0, "ParamBodyPosY": 0}},
        ]
    if expression == "amused":
        return [
            {"t": 0.0, "ease": "easeOut", "params": {"ParamAngleZ": 12, "ParamAngleX": 8}},
            {"t": 0.7, "ease": "easeInOut", "params": {"ParamAngleZ": -10, "ParamAngleX": -6}},
            {"t": 1.6, "ease": "easeOut", "params": {"ParamAngleZ": 0, "ParamAngleX": 0}},
        ]
    if expression == "shy":
        return [
            {"t": 0.0, "ease": "easeOut", "params": {"ParamAngleY": -8, "ParamAngleX": -10, "ParamAngleZ": 8}},
            {"t": 1.3, "ease": "easeOut", "params": {"ParamAngleY": -2, "ParamAngleX": 0, "ParamAngleZ": 0}},
        ]
    return [
        {"t": 0.0, "ease": "easeOut", "params": {"ParamAngleY": 5, "ParamAngleZ": 6}},
        {"t": 0.55, "ease": "easeInOut", "params": {"ParamAngleY": -4, "ParamAngleZ": -5}},
        {"t": 1.3, "ease": "easeOut", "params": {"ParamAngleY": 0, "ParamAngleZ": 0}},
    ]


async def _generate_llm_reply(
    message: str,
    persona: str,
    provider: str,
    model: str,
    endpoint: str,
    api_key: str,
) -> str:
    sys_prompt = (
        f"You are {persona}, an expressive Live2D VTuber companion in Yuki Studio. "
        "Reply concisely in 1-2 lively sentences."
    )

    if provider == "ollama":
        url = (endpoint or "http://127.0.0.1:11434").rstrip("/") + "/api/chat"
        async with httpx.AsyncClient(timeout=20.0) as client:
            r = await client.post(
                url,
                json={
                    "model": model or "llama3.2",
                    "stream": False,
                    "messages": [
                        {"role": "system", "content": sys_prompt},
                        {"role": "user", "content": message},
                    ],
                },
            )
            r.raise_for_status()
            data = r.json()
            return str(data.get("message", {}).get("content", "")).strip() or "Got it!"

    if provider == "openai":
        key = api_key or os.environ.get("OPENAI_API_KEY", "")
        url = (endpoint or "https://api.openai.com/v1").rstrip("/") + "/chat/completions"
        async with httpx.AsyncClient(timeout=20.0) as client:
            r = await client.post(
                url,
                headers={"Authorization": f"Bearer {key}"},
                json={
                    "model": model or "gpt-4o-mini",
                    "messages": [
                        {"role": "system", "content": sys_prompt},
                        {"role": "user", "content": message},
                    ],
                    "max_tokens": 120,
                },
            )
            r.raise_for_status()
            data = r.json()
            return str(data["choices"][0]["message"]["content"]).strip()

    if provider == "gemini":
        key = api_key or os.environ.get("GEMINI_API_KEY", "")
        mdl = model or "gemini-2.0-flash"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent?key={key}"
        async with httpx.AsyncClient(timeout=20.0) as client:
            r = await client.post(
                url,
                json={
                    "contents": [{"parts": [{"text": f"{sys_prompt}\nUser: {message}"}]}],
                },
            )
            r.raise_for_status()
            data = r.json()
            return str(data["candidates"][0]["content"]["parts"][0]["text"]).strip()

    # Local zero-config persona fallback
    expr = infer_expression(message)
    if expr == "surprised":
        return f"Whoa, really?! '{message[:60]}' — that caught me totally off guard!"
    if expr == "focused":
        return f"Let me think about '{message[:60]}' — we can totally figure this out together!"
    if expr == "shy":
        return "H-hey, don't say stuff like that out of nowhere... you're making me blush!"
    if expr == "sleepy":
        return "Mmm... sounds cozy. Maybe a quick stretch and some tea first?"
    return f"Hey! I heard you say: {message[:80]} — let's make something awesome in Yuki Studio!"


async def _dispatch_to_avatar(reply: str, expression: str, keyframes: list[dict[str, Any]]) -> int:
    targets = agent_driver.hub.resolve_targets("primary")
    req_id = f"ai-{uuid.uuid4().hex[:8]}"
    delivered = 0
    for client in targets:
        try:
            await client.ws.send_json(
                {
                    "type": "perform",
                    "requestId": req_id,
                    "mode": "interrupt",
                    "payload": {
                        "requestId": req_id,
                        "expression": expression,
                        "speech": {"text": reply, "rate": 1.05},
                        "keyframes": keyframes,
                    },
                    "allowAudio": True,
                    "allowRecord": False,
                }
            )
            delivered += 1
        except Exception:
            await agent_driver.hub.unregister(client.client_id)
    return delivered


@router.post("/api/ai/chat")
async def api_ai_chat(request: Request) -> dict[str, Any]:
    body = await request.json()
    message = str(body.get("message", "")).strip()
    if not message:
        return {"ok": False, "error": "Empty message"}

    persona = str(body.get("persona") or "Yuki")
    provider = str(body.get("provider") or "local").lower()
    model = str(body.get("model") or "")
    endpoint = str(body.get("endpoint") or "")
    api_key = str(body.get("apiKey") or "")

    try:
        reply = await _generate_llm_reply(message, persona, provider, model, endpoint, api_key)
    except Exception as exc:
        reply = f"Oops, {provider} didn't respond ({exc.__class__.__name__}), so I'm replying locally!"

    expression = infer_expression(f"{message} {reply}")
    keyframes = build_gesture_keyframes(expression)
    delivered = await _dispatch_to_avatar(reply, expression, keyframes)

    return {
        "ok": True,
        "reply": reply,
        "expression": expression,
        "keyframes": keyframes,
        "deliveredToAvatar": delivered,
    }


@router.post("/api/ai/stream-chat")
async def api_stream_chat(request: Request) -> dict[str, Any]:
    """Ingest a Twitch/YouTube/Discord live chat message and react on the avatar."""
    body = await request.json()
    platform = str(body.get("platform") or "twitch")
    author = str(body.get("author") or "Viewer")
    text = str(body.get("text") or "").strip()
    if not text:
        return {"ok": False, "error": "Empty chat text"}

    expression = infer_expression(text)
    reply = f"Thanks {author} on {platform}! {text[:80]}"
    keyframes = build_gesture_keyframes(expression)
    delivered = await _dispatch_to_avatar(reply, expression, keyframes)
    return {
        "ok": True,
        "platform": platform,
        "author": author,
        "reply": reply,
        "expression": expression,
        "deliveredToAvatar": delivered,
    }
