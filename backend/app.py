"""Local, read-only TikTok LIVE bridge for Dualarin Fazileti LIVE AI.

This service never logs into TikTok and never sends chat messages.
"""
from __future__ import annotations

import asyncio
import os
import time
from collections import deque
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

def _load_local_env() -> None:
    """Load backend/.env without overriding variables already set by the shell."""
    env_path = os.path.join(os.path.dirname(__file__), ".env")
    if not os.path.isfile(env_path):
        return
    try:
        with open(env_path, "r", encoding="utf-8") as env_file:
            for raw_line in env_file:
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                name, value = line.split("=", 1)
                name = name.strip()
                value = value.strip()
                if value[:1] == value[-1:] and value[:1] in ("'", '"') and len(value) >= 2:
                    value = value[1:-1]
                if name and name not in os.environ:
                    os.environ[name] = value
    except OSError:
        # Keep startup deterministic; a missing/unreadable .env leaves auth disabled.
        return


_load_local_env()
API_KEY = os.getenv("LIVE_AI_API_KEY", "").strip()
MAX_EVENTS = 500
events: deque[dict[str, Any]] = deque(maxlen=MAX_EVENTS)
clients: set[WebSocket] = set()
state: dict[str, Any] = {
    "status": "idle",
    "username": None,
    "connected_at": None,
    "last_error": None,
}
tiktok_client: Any = None
tiktok_task: asyncio.Task | None = None
lock = asyncio.Lock()


class ConnectRequest(BaseModel):
    username: str = Field(min_length=2, max_length=30, pattern=r"^@?[A-Za-z0-9._]+$")


def _authorized(value: str | None) -> bool:
    # Refuse all control-plane access until an explicit local secret is configured.
    return bool(API_KEY) and value == API_KEY


def _clean(value: Any, limit: int = 300) -> str:
    return str(value or "").strip()[:limit]


async def publish(kind: str, payload: dict[str, Any]) -> None:
    item = {
        "id": int(time.time() * 1000),
        "type": kind,
        "ts": time.time(),
        **payload,
    }
    events.append(item)
    stale: list[WebSocket] = []
    for socket in tuple(clients):
        try:
            await socket.send_json(item)
        except Exception:
            stale.append(socket)
    for socket in stale:
        clients.discard(socket)


async def _stop_client() -> None:
    global tiktok_client, tiktok_task
    client, task = tiktok_client, tiktok_task
    tiktok_client = None
    tiktok_task = None
    if client is not None:
        try:
            await client.disconnect()
        except Exception:
            pass
    if task is not None and not task.done():
        task.cancel()
        try:
            await task
        except (asyncio.CancelledError, Exception):
            pass


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    await _stop_client()


app = FastAPI(title="Dualarin Fazileti LIVE AI Bridge", version="0.1.0", lifespan=lifespan)
origins = [x.strip() for x in os.getenv("LIVE_AI_ALLOWED_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000").split(",") if x.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-API-Key"],
)


@app.get("/")
async def dashboard():
    """Serve the dashboard locally; the API secret stays out of the HTML."""
    page = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "index.html"))
    return FileResponse(page, media_type="text/html")


@app.get("/health")
async def health():
    return {"ok": True, "service": "dualari-live-bridge", "version": "0.1.0"}


@app.get("/api/status")
async def get_status(x_api_key: str | None = Header(default=None)):
    if not _authorized(x_api_key):
        raise HTTPException(status_code=401, detail="Invalid or missing LIVE_AI_API_KEY")
    return {**state, "events_buffered": len(events), "connected": bool(tiktok_client and tiktok_client.connected)}


@app.get("/api/events")
async def get_events(since: int = 0, x_api_key: str | None = Header(default=None)):
    if not _authorized(x_api_key):
        raise HTTPException(status_code=401, detail="Invalid or missing LIVE_AI_API_KEY")
    return {"events": [e for e in events if e["id"] > since], "buffer_limit": MAX_EVENTS}


@app.post("/api/connect")
async def connect(req: ConnectRequest, x_api_key: str | None = Header(default=None)):
    global tiktok_client, tiktok_task
    if not _authorized(x_api_key):
        raise HTTPException(status_code=401, detail="Invalid or missing LIVE_AI_API_KEY")
    username = req.username.lstrip("@")
    async with lock:
        if tiktok_client is not None and state["username"] == username and tiktok_client.connected:
            return {"ok": True, "status": "connected", "username": username}
        await _stop_client()
        state.update(status="connecting", username=username, connected_at=None, last_error=None)
        await publish("bridge_status", {"status": "connecting", "username": username})
        try:
            from TikTokLive import TikTokLiveClient
            from TikTokLive.events import ConnectEvent, DisconnectEvent, CommentEvent, FollowEvent, GiftEvent
        except ImportError as exc:
            state.update(status="error", last_error="TikTokLive dependency is not installed")
            raise HTTPException(status_code=503, detail="Install backend requirements first") from exc

        client = TikTokLiveClient(unique_id=username)
        tiktok_client = client

        @client.on(ConnectEvent)
        async def on_connect(event):
            state.update(status="connected", connected_at=time.time(), last_error=None)
            await publish("bridge_status", {"status": "connected", "username": username})

        @client.on(DisconnectEvent)
        async def on_disconnect(event):
            state.update(status="disconnected")
            await publish("bridge_status", {"status": "disconnected", "username": username})

        @client.on(CommentEvent)
        async def on_comment(event):
            await publish("comment", {
                "user": _clean(getattr(event.user, "nickname", "İzleyici"), 80),
                "username": _clean(getattr(event.user, "unique_id", ""), 80),
                "comment": _clean(event.comment, 500),
            })

        @client.on(FollowEvent)
        async def on_follow(event):
            await publish("follow", {
                "user": _clean(getattr(event.user, "nickname", "İzleyici"), 80),
                "username": _clean(getattr(event.user, "unique_id", ""), 80),
            })

        @client.on(GiftEvent)
        async def on_gift(event):
            gift = getattr(event, "gift", None)
            if gift is None:
                return
            # A streakable gift is emitted repeatedly while the user taps.
            # Count only the final event to avoid double-counting.
            if getattr(gift, "streakable", False) and getattr(event, "streaking", False):
                return
            await publish("gift", {
                "user": _clean(getattr(event.user, "nickname", "İzleyici"), 80),
                "gift": _clean(getattr(gift, "name", "Hediye"), 100),
                "quantity": max(1, int(getattr(event, "repeat_count", 1) or 1)),
            })

        try:
            tiktok_task = await client.start()
        except Exception as exc:
            tiktok_client = None
            state.update(status="error", last_error=_clean(exc, 240))
            await publish("bridge_status", {"status": "error", "message": state["last_error"]})
            raise HTTPException(status_code=502, detail="TikTok LIVE connection could not start") from exc
    return {"ok": True, "status": "connecting", "username": username}


@app.post("/api/disconnect")
async def disconnect(x_api_key: str | None = Header(default=None)):
    if not _authorized(x_api_key):
        raise HTTPException(status_code=401, detail="Invalid or missing LIVE_AI_API_KEY")
    async with lock:
        await _stop_client()
        state.update(status="idle", username=None, connected_at=None, last_error=None)
        await publish("bridge_status", {"status": "idle"})
    return {"ok": True, "status": "idle"}


@app.websocket("/ws")
async def websocket_feed(socket: WebSocket, token: str = ""):
    if not _authorized(token):
        await socket.close(code=1008)
        return
    await socket.accept()
    clients.add(socket)
    try:
        await socket.send_json({"type": "snapshot", "status": state["status"], "events": list(events)})
        while True:
            await socket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        clients.discard(socket)
