import os
import tempfile
import time
import unittest
from fastapi.testclient import TestClient

import management
from app import app


class ManagementApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        management.DB_PATH = os.path.join(self.tmp.name, "test.sqlite3")
        os.environ["LIVE_AI_API_KEY"] = "management-test-key"
        management.init_db()
        self.client = TestClient(app)
        self.headers = {"X-API-Key": "management-test-key"}

    def tearDown(self):
        self.client.close()
        self.tmp.cleanup()

    def test_connection_context_closes_sqlite_handle(self):
        db = management.connect()
        with db:
            db.execute("SELECT 1")
        with self.assertRaises(Exception):
            db.execute("SELECT 1")

    def test_connection_context_rolls_back_and_closes_on_error(self):
        db = management.connect()
        with self.assertRaises(RuntimeError):
            with db:
                db.execute("INSERT INTO notes(body, created_at) VALUES(?, ?)", ("rollback-check", time.time()))
                raise RuntimeError("force rollback")
        with self.assertRaises(Exception):
            db.execute("SELECT 1")
        with management.connect() as check:
            count = check.execute("SELECT COUNT(*) FROM notes WHERE body='rollback-check'").fetchone()[0]
        self.assertEqual(count, 0)

    def test_auth_required_for_management_endpoints(self):
        response = self.client.get("/api/management/overview")
        self.assertEqual(response.status_code, 401)

    def test_comment_is_persisted_classified_and_creates_prayer_and_draft(self):
        management.record_event({
            "id": 1001, "type": "comment", "ts": time.time(),
            "user": "Ayşe", "username": "ayse", "comment": "Annem için dua eder misiniz?"
        })
        overview = self.client.get("/api/management/overview", headers=self.headers)
        self.assertEqual(overview.status_code, 200)
        self.assertEqual(overview.json()["counts"]["comment"], 1)
        self.assertEqual(overview.json()["pending_prayers"], 1)
        self.assertEqual(overview.json()["pending_drafts"], 1)

        prayers = self.client.get("/api/management/prayers", headers=self.headers).json()["items"]
        self.assertEqual(len(prayers), 1)
        self.assertEqual(prayers[0]["user"], "Ayşe")
        self.assertIn("dua", prayers[0]["text"].lower())

        drafts = self.client.get("/api/management/drafts", headers=self.headers).json()["items"]
        self.assertEqual(len(drafts), 1)
        self.assertEqual(drafts[0]["category"], "prayer")
        self.assertTrue(drafts[0]["draft"])

    def test_classifier_uses_word_boundaries_and_turkish_text(self):
        self.assertEqual(management.classify_comment("DUA eder misiniz?"), "prayer")
        self.assertEqual(management.classify_comment("Vitamin önerir misiniz?"), "question")
        self.assertEqual(management.classify_comment("Selam, hayırlı yayınlar"), "greeting")
        self.assertEqual(management.classify_comment("Bugün hava çok güzel"), "general")

    def test_duplicate_remote_event_is_not_counted_twice(self):
        event = {"id": 2002, "type": "comment", "ts": time.time(),
                 "user": "Ali", "comment": "Selam"}
        management.record_event(event)
        management.record_event(event)
        overview = self.client.get("/api/management/overview", headers=self.headers).json()
        self.assertEqual(overview["counts"]["comment"], 1)
        self.assertEqual(overview["pending_drafts"], 1)

    def test_follow_and_gift_reporting(self):
        management.record_event({"id": 3001, "type": "follow", "ts": time.time(), "user": "Mert"})
        management.record_event({"id": 3002, "type": "gift", "ts": time.time(),
                                 "user": "Mert", "gift": "Rose", "quantity": 3})
        report = self.client.get("/api/management/reports?days=365", headers=self.headers)
        self.assertEqual(report.status_code, 200)
        self.assertEqual(report.json()["totals"]["follow"], 1)
        self.assertEqual(report.json()["totals"]["gift"], 1)
        self.assertEqual(report.json()["gifts"][0]["gift"], "Rose")
        self.assertEqual(report.json()["gifts"][0]["quantity"], 3)

    def test_prayer_and_draft_status_updates(self):
        management.record_event({"id": 4001, "type": "comment", "ts": time.time(),
                                 "user": "Zeynep", "comment": "Benim için dua edin"})
        prayer_id = self.client.get("/api/management/prayers", headers=self.headers).json()["items"][0]["id"]
        draft_id = self.client.get("/api/management/drafts", headers=self.headers).json()["items"][0]["id"]
        p = self.client.patch(f"/api/management/prayers/{prayer_id}", headers=self.headers,
                              json={"status": "answered"})
        d = self.client.patch(f"/api/management/drafts/{draft_id}", headers=self.headers,
                              json={"draft": "Allah şifa versin.", "status": "approved"})
        self.assertEqual(p.status_code, 200)
        self.assertEqual(d.status_code, 200)
        self.assertEqual(self.client.get("/api/management/prayers?status=answered",
                                         headers=self.headers).json()["items"][0]["status"], "answered")
        self.assertEqual(self.client.get("/api/management/drafts?status=approved",
                                         headers=self.headers).json()["items"][0]["draft"], "Allah şifa versin.")

    def test_content_library_and_notes_are_available(self):
        content = self.client.get("/api/management/content", headers=self.headers)
        self.assertEqual(content.status_code, 200)
        self.assertGreaterEqual(len(content.json()["items"]), 4)
        saved = self.client.post("/api/management/notes", headers=self.headers,
                                 json={"body": "Yayın notu"})
        self.assertEqual(saved.status_code, 200)
        notes = self.client.get("/api/management/notes", headers=self.headers).json()["items"]
        self.assertEqual(notes[0]["body"], "Yayın notu")

    def test_csv_export_contains_persisted_events(self):
        management.record_event({"id": 5001, "type": "follow", "ts": time.time(), "user": "Deniz"})
        response = self.client.get("/api/management/export.csv", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertIn("follow", response.text)
        self.assertIn("Deniz", response.text)


if __name__ == "__main__":
    unittest.main()
