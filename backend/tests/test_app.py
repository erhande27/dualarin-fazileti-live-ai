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


if __name__ == "__main__":
    unittest.main()
