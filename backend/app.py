"""Local, read-only TikTok LIVE bridge for Dualarin Fazileti LIVE AI.

The bridge never logs into TikTok and never sends chat messages. TikTokLive is
an unofficial dependency; reconnects are best-effort, not a service guarantee.
"""
from __future__ import annotations

import asyncio
import os
import time
from collections import deque
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Query, WebSocket, WebSocketDisconnect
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
                name, value = name.strip(), value.strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
                    value = value[1:-1]
                if name and name not in os.environ:
                    os.environ[name] = value
    except OSError:
        return


_load_local_env()
API_KEY = os.getenv("LIVE_AI_API_KEY", "").strip()
from management import router as management_router, record_event, init_db, list_persisted_events
MAX_EVENTS = 500
RECONNECT_INITIAL_SECONDS = 2
RECONNECT_MAX_SECONDS = 30
events: deque[dict[str, Any]] = deque(maxlen=MAX_EVENTS)
last_event_id = 0
clients: set[WebSocket] = set()
state: dict[str, Any] = {
    "status": "idle",
    "username": None,
    "connected_at": None,
    "last_error": None,
    "reconnect_attempt": 0,
}
tiktok_client: Any = None
reconnect_task: asyncio.Task | None = None
desired_username: str | None = None
lock = asyncio.Lock()


class ConnectRequest(BaseModel):
    username: str = Field(min_length=2, max_length=30, pattern=r"^@?[A-Za-z0-9._]+$")


def _authorized(value: str | None) -> bool:
    return bool(API_KEY) and value == API_KEY


def _clean(value: Any, limit: int = 300) -> str:
    return str(value or "").strip()[:limit]


async def publish(kind: str, payload: dict[str, Any]) -> None:
    global last_event_id
    last_event_id = max(int(time.time() * 1000), last_event_id + 1)
    item = {"id": last_event_id, "type": kind, "ts": time.time(), **payload}
    events.append(item)
    try:
        record_event(item)
    except Exception as exc:
        state.update(last_error=f"Persistence error: {_clean(exc, 180)}")
    stale: list[WebSocket] = []
    for socket in tuple(clients):
        try:
            await socket.send_json(item)
        except Exception:
            stale.append(socket)
    for socket in stale:
        clients.discard(socket)


def _make_client(username: str):
    """Create a fresh TikTokLive client and attach all supported event handlers."""
    from TikTokLive import TikTokLiveClient
    from TikTokLive.events import ConnectEvent, DisconnectEvent, CommentEvent, FollowEvent, GiftEvent

    client = TikTokLiveClient(unique_id=username)

    @client.on(ConnectEvent)
    async def on_connect(event):
        state.update(status="connected", connected_at=time.time(), last_error=None, reconnect_attempt=0)
        await publish("bridge_status", {"status": "connected", "username": username})

    @client.on(DisconnectEvent)
    async def on_disconnect(event):
        if desired_username == username:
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
        # A streakable gift emits intermediate updates; count only its final event.
        if getattr(gift, "streakable", False) and getattr(event, "streaking", False):
            return
        await publish("gift", {
            "user": _clean(getattr(event.user, "nickname", "İzleyici"), 80),
            "gift": _clean(getattr(gift, "name", "Hediye"), 100),
            "quantity": max(1, int(getattr(event, "repeat_count", 1) or 1)),
        })
    return client


async def _connection_supervisor(username: str, first_client: Any) -> None:
    """Keep trying while the user has not explicitly disconnected."""
    global tiktok_client
    client = first_client
    delay = RECONNECT_INITIAL_SECONDS
    attempt = 0
    try:
        while desired_username == username:
            tiktok_client = client
            try:
                await client.start()
                # Some TikTokLive versions return after opening the socket; others
                # wait until it closes. Support both behaviours.
                while desired_username == username and bool(getattr(client, "connected", False)):
                    await asyncio.sleep(1)
                if desired_username == username:
                    raise RuntimeError("TikTok LIVE bağlantısı kapandı")
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                if desired_username != username:
                    break
                attempt += 1
                state.update(
                    status="reconnecting",
                    last_error=_clean(exc, 240),
                    reconnect_attempt=attempt,
                )
                await publish("bridge_status", {
                    "status": "reconnecting",
                    "username": username,
                    "attempt": attempt,
                    "retry_in": delay,
                    "message": state["last_error"],
                })
            finally:
                if client is not None:
                    try:
                        await client.disconnect()
                    except Exception:
                        pass
                if tiktok_client is client:
                    tiktok_client = None
            if desired_username != username:
                break
            await asyncio.sleep(delay)
            delay = min(delay * 2, RECONNECT_MAX_SECONDS)
            try:
                client = _make_client(username)
            except Exception as exc:
                state.update(status="error", last_error=_clean(exc, 240))
                await publish("bridge_status", {"status": "error", "username": username, "message": state["last_error"]})
                await asyncio.sleep(delay)
    finally:
        if tiktok_client is client:
            tiktok_client = None


async def _stop_client() -> None:
    global tiktok_client, reconnect_task, desired_username
    desired_username = None
    task = reconnect_task
    reconnect_task = None
    client = tiktok_client
    if task is not None and not task.done():
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    if client is not None:
        try:
            await client.disconnect()
        except Exception:
            pass
    tiktok_client = None


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    await _stop_client()


app = FastAPI(title="Dualarin Fazileti LIVE AI Bridge", version="0.3.0", lifespan=lifespan)
app.include_router(management_router)
init_db()
origins = [x.strip() for x in os.getenv(
    "LIVE_AI_ALLOWED_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000"
).split(",") if x.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["Content-Type", "X-API-Key"],
)


@app.get("/")
async def dashboard():
    page = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "index.html"))
    return FileResponse(page, media_type="text/html")


@app.get("/health")
async def health():
    return {"ok": True, "service": "dualari-live-bridge", "version": "0.3.0", "management": True, "persistent_storage": True}


@app.get("/api/status")
async def get_status(x_api_key: str | None = Header(default=None)):
    if not _authorized(x_api_key):
        raise HTTPException(status_code=401, detail="Invalid or missing LIVE_AI_API_KEY")
    connected = bool(tiktok_client and getattr(tiktok_client, "connected", False))
    return {**state, "events_buffered": len(events), "connected": connected}


@app.get("/api/events")
async def get_events(
    since: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    x_api_key: str | None = Header(default=None),
):
    if not _authorized(x_api_key):
        raise HTTPException(status_code=401, detail="Invalid or missing LIVE_AI_API_KEY")
    items = list_persisted_events(since=since, limit=limit)
    next_since = items[-1]["id"] if items else since
    return {
        "events": items,
        "buffer_limit": MAX_EVENTS,
        "next_since": next_since,
        "source": "sqlite",
    }


@app.post("/api/connect")
async def connect(req: ConnectRequest, x_api_key: str | None = Header(default=None)):
    global reconnect_task, desired_username, tiktok_client
    if not _authorized(x_api_key):
        raise HTTPException(status_code=401, detail="Invalid or missing LIVE_AI_API_KEY")
    username = req.username.lstrip("@")
    async with lock:
        if desired_username == username and reconnect_task is not None and not reconnect_task.done():
            return {"ok": True, "status": state["status"], "username": username}
        await _stop_client()
        try:
            first_client = _make_client(username)
        except ImportError as exc:
            state.update(status="error", last_error="TikTokLive dependency is not installed")
            raise HTTPException(status_code=503, detail="Install backend requirements first") from exc
        desired_username = username
        tiktok_client = first_client
        state.update(
            status="connecting", username=username, connected_at=None,
            last_error=None, reconnect_attempt=0,
        )
        await publish("bridge_status", {"status": "connecting", "username": username})
        reconnect_task = asyncio.create_task(_connection_supervisor(username, first_client))
    return {"ok": True, "status": "connecting", "username": username}


@app.post("/api/disconnect")
async def disconnect(x_api_key: str | None = Header(default=None)):
    if not _authorized(x_api_key):
        raise HTTPException(status_code=401, detail="Invalid or missing LIVE_AI_API_KEY")
    async with lock:
        await _stop_client()
        state.update(status="idle", username=None, connected_at=None, last_error=None, reconnect_attempt=0)
        await publish("bridge_status", {"status": "idle"})
    return {"ok": True, "status": "idle"}


@app.websocket("/ws")
async def websocket_feed(socket: WebSocket):
    # Do not put the API key in the WebSocket URL: URLs may be retained in
    # proxy/access logs. Receive it in the encrypted WebSocket message instead.
    await socket.accept()
    try:
        auth_message = await asyncio.wait_for(socket.receive_json(), timeout=10)
        token = auth_message.get("token", "") if isinstance(auth_message, dict) else ""
    except (asyncio.TimeoutError, ValueError, WebSocketDisconnect):
        await socket.close(code=1008)
        return
    if not _authorized(token):
        await socket.close(code=1008)
        return
    clients.add(socket)
    try:
        await socket.send_json({"type": "snapshot", "status": state["status"], "events": list(events)})
        while True:
            await socket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        clients.discard(socket)
