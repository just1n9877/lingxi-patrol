from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models import Alert, Camera


def _headers(client: TestClient) -> dict[str, str]:
    response = client.post("/auth/login", json={"username": "admin", "password": "admin123"})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _create_alert() -> int:
    db = SessionLocal()
    try:
        camera = Camera(name="API Test Camera", location="Test gate", is_active=True)
        db.add(camera)
        db.flush()
        alert = Alert(
            level="high",
            alert_type="roi_intrusion",
            triggered_at=datetime.now(timezone.utc),
            track_id=3,
            camera_id=camera.id,
            keyframe_path="storage/frames/missing-api-test.jpg",
            reason="entered restricted zone",
            reason_json={"zone_name": "Restricted Zone", "dwell_time_seconds": 8.0},
            is_confirmed=False,
        )
        db.add(alert)
        db.commit()
        return int(alert.id)
    finally:
        db.close()


def test_alert_analysis_api_auth_fallback_and_not_found() -> None:
    with TestClient(app) as client:
        alert_id = _create_alert()

        unauth = client.post(f"/alerts/{alert_id}/analysis/run")
        assert unauth.status_code in {401, 403}

        headers = _headers(client)
        missing = client.get("/alerts/999999/analysis", headers=headers)
        assert missing.status_code == 404

        empty = client.get(f"/alerts/{alert_id}/analysis", headers=headers)
        assert empty.status_code == 200
        assert empty.json() is None

        first = client.post(f"/alerts/{alert_id}/analysis/run", headers=headers)
        assert first.status_code == 200
        body = first.json()
        assert body["mode"] == "evidence_only"
        assert body["status"] in {"success", "fallback"}
        assert body["confidence"] >= 0
        assert "rule" in body["evidence_used"]

        second = client.post(f"/alerts/{alert_id}/analysis/run", headers=headers)
        assert second.status_code == 200
        assert second.json()["id"] == body["id"]
