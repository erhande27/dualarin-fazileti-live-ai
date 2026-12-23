import asyncio
import sys
import types
from types import SimpleNamespace
from unittest.mock import patch
import os
import tempfile
import unittest
import management
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

os.environ["LIVE_AI_API_KEY"] = "test-secret"
import app as app_module
from app import app, events, state




class FakeConnectEvent:
    pass

class FakeDisconnectEvent:
    pass

class FakeCommentEvent:
    pass

class FakeFollowEvent:
    pass

class FakeGiftEvent:
    pass

class FakeTikTokClient:
    instance = None

    def __init__(self, unique_id):
        self.unique_id = unique_id
        self.connected = False
        self.handlers = {}
        FakeTikTokClient.instance = self

    def on(self, event_type):
        def decorator(handler):
            self.handlers[event_type] = handler
            return handler
        return decorator

    async def start(self):
        self.connected = True
        return None

    async def disconnect(self):
        self.connected = False


def fake_tiktok_modules():
    package = types.ModuleType("TikTokLive")
    package.TikTokLiveClient = FakeTikTokClient

    event_module = types.ModuleType("TikTokLive.events")
    event_module.ConnectEvent = FakeConnectEvent
    event_module.DisconnectEvent = FakeDisconnectEvent
    event_module.CommentEvent = FakeCommentEvent
    event_module.FollowEvent = FakeFollowEvent
    event_module.GiftEvent = FakeGiftEvent

    return {
        "TikTokLive": package,
        "TikTokLive.events": event_module,
    }


class BridgeApiTests(unittest.TestCase):
    def setUp(self):
        self.original_db_path = management.DB_PATH
        self.tmp = tempfile.TemporaryDirectory()
        management.DB_PATH = os.path.join(self.tmp.name, "bridge-test.sqlite3")
        management.init_db()
        events.clear()
        state.update(status="idle", username=None, connected_at=None, last_error=None, reconnect_attempt=0)
        app_module.tiktok_client = None
        app_module.reconnect_task = None
        app_module.desired_username = None
        self.client = TestClient(app)

    def tearDown(self):
        self.client.post("/api/disconnect", headers={"X-API-Key": "test-secret"})
        self.client.close()
        management.DB_PATH = self.original_db_path
        self.tmp.cleanup()

    def test_dashboard_is_served_locally(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Duaların Fazileti", response.text)

    def test_health_is_public(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["ok"])

    def test_status_requires_key(self):
        self.assertEqual(self.client.get("/api/status").status_code, 401)
        response = self.client.get("/api/status", headers={"X-API-Key": "test-secret"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["connected"])

    def test_event_feed_requires_key(self):
        self.assertEqual(self.client.get("/api/events").status_code, 401)
        response = self.client.get("/api/events", headers={"X-API-Key": "test-secret"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["events"], [])

    def test_invalid_username_rejected(self):
        response = self.client.post(
            "/api/connect",
            headers={"X-API-Key": "test-secret"},
            json={"username": "https://bad.example"},
        )
        self.assertEqual(response.status_code, 422)

    def test_disconnect_requires_key(self):
        self.assertEqual(self.client.post("/api/disconnect").status_code, 401)

    def test_websocket_rejects_invalid_first_message_token(self):
        with self.client.websocket_connect("/ws") as websocket:
            websocket.send_json({"token": "wrong-secret"})
            with self.assertRaises(WebSocketDisconnect) as closed:
                websocket.receive_json()
            self.assertEqual(closed.exception.code, 1008)

    def test_websocket_authenticates_token_in_first_message(self):
        with self.client.websocket_connect("/ws") as websocket:
            websocket.send_json({"token": "test-secret"})
            snapshot = websocket.receive_json()
            self.assertEqual(snapshot["type"], "snapshot")

    def test_event_ids_are_strictly_increasing(self):
        from app import publish
        asyncio.run(publish("comment", {"comment": "bir"}))
        asyncio.run(publish("comment", {"comment": "iki"}))
        self.assertGreater(events[-1]["id"], events[-2]["id"])

    def test_event_feed_reads_persisted_history_after_memory_buffer_is_cleared(self):
        from app import publish

        asyncio.run(publish("comment", {
            "user": "Kalıcı İzleyici",
            "username": "kalici",
            "comment": "Annem için dua eder misiniz?"
        }))
        events.clear()

        response = self.client.get(
            "/api/events?since=0&limit=25",
            headers={"X-API-Key": "test-secret"},
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["source"], "sqlite")
        self.assertEqual(len(body["events"]), 1)
        self.assertEqual(body["events"][0]["user"], "Kalıcı İzleyici")
        self.assertEqual(body["events"][0]["category"], "prayer")
        self.assertGreater(body["next_since"], 0)

    def test_event_feed_rejects_invalid_cursor_and_limit(self):
        headers = {"X-API-Key": "test-secret"}
        self.assertEqual(self.client.get("/api/events?since=-1", headers=headers).status_code, 422)
        self.assertEqual(self.client.get("/api/events?limit=501", headers=headers).status_code, 422)

    def test_follow_event_is_recorded_and_returned_by_api(self):
        from app import publish

        asyncio.run(publish("follow", {"user": "Test İzleyici", "username": "testuser"}))
        response = self.client.get(
            "/api/events", headers={"X-API-Key": "test-secret"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["events"]), 1)
        event = response.json()["events"][0]
        self.assertEqual(event["type"], "follow")
        self.assertEqual(event["user"], "Test İzleyici")
        self.assertEqual(event["username"], "testuser")

    def test_gift_event_is_recorded_and_returned_by_api(self):
        from app import publish

        asyncio.run(publish("gift", {"user": "Test İzleyici", "gift": "Rose", "quantity": 3}))
        response = self.client.get(
            "/api/events", headers={"X-API-Key": "test-secret"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["events"]), 1)
        event = response.json()["events"][0]
        self.assertEqual(event["type"], "gift")
        self.assertEqual(event["user"], "Test İzleyici")
        self.assertEqual(event["gift"], "Rose")
        self.assertEqual(event["quantity"], 3)


    def test_real_follow_listener_with_fake_client(self):
        with patch.dict(sys.modules, fake_tiktok_modules()):
            response = self.client.post(
                "/api/connect",
                headers={"X-API-Key": "test-secret"},
                json={"username": "testuser"},
            )
            self.assertEqual(response.status_code, 200)

            fake = FakeTikTokClient.instance
            handler = fake.handlers[FakeFollowEvent]

            asyncio.run(handler(SimpleNamespace(
                user=SimpleNamespace(
                    nickname="Test İzleyici",
                    unique_id="testuser"
                )
            )))

        follow_events = [e for e in events if e["type"] == "follow"]
        self.assertEqual(len(follow_events), 1)
        self.assertEqual(follow_events[0]["user"], "Test İzleyici")
        self.assertEqual(follow_events[0]["username"], "testuser")
        self.client.post("/api/disconnect", headers={"X-API-Key": "test-secret"})

    def test_real_gift_listener_and_streak_filter_with_fake_client(self):
        with patch.dict(sys.modules, fake_tiktok_modules()):
            response = self.client.post(
                "/api/connect",
                headers={"X-API-Key": "test-secret"},
                json={"username": "testuser"},
            )
            self.assertEqual(response.status_code, 200)

            fake = FakeTikTokClient.instance
            handler = fake.handlers[FakeGiftEvent]
            user = SimpleNamespace(
                nickname="Test İzleyici",
                unique_id="testuser"
            )
            gift = SimpleNamespace(name="Rose", streakable=True)

            # Seri hediyenin devam olayı sayılmamalı.
            asyncio.run(handler(SimpleNamespace(
                user=user,
                gift=gift,
                streaking=True,
                repeat_count=1
            )))

            # Serinin tamamlandığı son olay sayılmalı.
            asyncio.run(handler(SimpleNamespace(
                user=user,
                gift=gift,
                streaking=False,
                repeat_count=3
            )))

        gift_events = [e for e in events if e["type"] == "gift"]
        self.assertEqual(len(gift_events), 1)
        self.assertEqual(gift_events[0]["user"], "Test İzleyici")
        self.assertEqual(gift_events[0]["gift"], "Rose")
        self.assertEqual(gift_events[0]["quantity"], 3)
        self.client.post("/api/disconnect", headers={"X-API-Key": "test-secret"})


if __name__ == "__main__":
    unittest.main()
