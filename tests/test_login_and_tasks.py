"""Run with: python -m unittest discover tests"""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient

from jarvis.api.server import app
from jarvis.plugins import task_manager

AUTH = ("me", "s3cret-é")


class JarvisTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for p in (
            patch.dict(os.environ, {"JARVIS_PASSWORD": AUTH[1]}),
            patch.object(task_manager, "DATA_FILE", os.path.join(tmp.name, "tasks.json")),
        ):
            p.start()
            self.addCleanup(p.stop)
        self.client = TestClient(app)

    def test_everything_but_health_needs_login(self):
        for path in ("/", "/docs", "/openapi.json", "/static/js/jarvis.js",
                     "/api/email/inbox", "/api/system/tasks"):
            self.assertEqual(self.client.get(path).status_code, 401, path)
            self.assertEqual(self.client.get(path, auth=AUTH).status_code, 200, path)
        self.assertEqual(self.client.get("/api/health").status_code, 200)

    def test_bad_credentials_rejected(self):
        self.assertEqual(self.client.get("/", auth=("me", "wrong")).status_code, 401)
        for header in ("Basic", "Basic !!!", "Basic bWU=", "Bearer abc"):
            r = self.client.get("/", headers={"Authorization": header})
            self.assertEqual(r.status_code, 401, header)

    def test_locked_without_password(self):
        with patch.dict(os.environ, {"JARVIS_PASSWORD": ""}):
            self.assertEqual(self.client.get("/", auth=("me", "")).status_code, 503)
            self.assertEqual(self.client.get("/api/health").status_code, 200)

    def test_other_websites_cannot_post(self):
        r = self.client.post("/api/system/tasks", json={"content": "x"}, auth=AUTH,
                             headers={"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(r.status_code, 403)

    def test_dashboard_and_chat_share_tasks(self):
        self.client.auth = AUTH
        self.client.post("/api/system/tasks", json={"content": "essay draft"})
        self.client.post("/api/chat", json={"message": "add task buy milk"})
        self.client.post("/api/system/tasks", json={"content": "laundry"})
        dashboard = self.client.get("/api/system/tasks").json()["report"]
        chat = self.client.post("/api/chat", json={"message": "list all tasks"}).json()["response"]
        self.assertEqual(dashboard, chat)
        for task in ("essay draft", "buy milk", "laundry"):
            self.assertIn(task, chat)


if __name__ == "__main__":
    unittest.main()
