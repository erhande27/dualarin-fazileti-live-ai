import asyncio
import os
import unittest
from fastapi.testclient import TestClient

os.environ["LIVE_AI_API_KEY"] = "test-secret"
from app import app, events, state


class BridgeApiTests(unittest.TestCase):
    def setUp(self):
        events.clear()
        state.update(status="idle", username=None, connected_at=None, last_error=None)
        self.client = TestClient(app)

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


if __name__ == "__main__":
    unittest.main()
