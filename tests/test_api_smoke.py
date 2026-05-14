from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

_TMPDIR = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_TMPDIR.name, 'smoke.db').as_posix()}"
os.environ["JWT_SECRET"] = "test-secret"
os.environ["MEDIAMTX_ENABLED"] = "false"

from fastapi.testclient import TestClient  # noqa: E402

from app.database import engine  # noqa: E402
from app.main import app  # noqa: E402


class ApiSmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.client.__exit__(None, None, None)
        engine.dispose()
        _TMPDIR.cleanup()

    def _auth_headers(self) -> dict[str, str]:
        response = self.client.post("/auth/login", json={"username": "admin", "password": "admin123"})
        self.assertEqual(response.status_code, 200)
        token = response.json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    def test_health_returns_ok(self) -> None:
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_authenticated_core_pages_are_reachable(self) -> None:
        headers = self._auth_headers()
        for path in ["/dashboard/summary", "/alerts", "/settings"]:
            response = self.client.get(path, headers=headers)
            self.assertEqual(response.status_code, 200, path)

    def test_register_rejects_invalid_email(self) -> None:
        response = self.client.post(
            "/auth/register",
            json={"username": "badmail", "email": "not-an-email", "password": "secret123"},
        )
        self.assertEqual(response.status_code, 422)

    def test_password_reset_requires_mail_settings(self) -> None:
        response = self.client.post(
            "/auth/password-reset/request",
            json={"email": "admin@lingxi-patrol.local"},
        )
        self.assertEqual(response.status_code, 503)
        self.assertIn("邮件服务未配置", response.json()["detail"])

    def test_camera_snapshot_requires_rtsp_url(self) -> None:
        headers = self._auth_headers()
        created = self.client.post(
            "/cameras",
            headers=headers,
            json={"name": "No RTSP Camera", "is_active": True},
        )
        self.assertEqual(created.status_code, 200)

        response = self.client.get(f"/cameras/{created.json()['id']}/snapshot", headers=headers)
        self.assertEqual(response.status_code, 400)
        self.assertIn("未配置 RTSP", response.json()["detail"])
