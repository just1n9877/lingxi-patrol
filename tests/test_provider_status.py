from __future__ import annotations

import json

from fastapi.testclient import TestClient

from app.config import settings
from app.main import app


def _headers(client: TestClient) -> dict[str, str]:
    response = client.post("/auth/login", json={"username": "admin", "password": "admin123"})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _guard_headers(client: TestClient) -> dict[str, str]:
    response = client.post("/auth/login", json={"username": "guard", "password": "guard123"})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_provider_status_requires_login_and_does_not_leak_keys(monkeypatch) -> None:
    monkeypatch.setattr(settings, "ark_api_key", "sk-ark-secret")
    monkeypatch.setattr(settings, "ark_vision_model", "doubao-vision-test")
    monkeypatch.setattr(settings, "openai_compatible_api_key", "sk-openai-secret")
    monkeypatch.setattr(settings, "openai_compatible_base_url", "https://llm.example.test/v1")
    monkeypatch.setattr(settings, "openai_compatible_vision_model", "vision-test")
    monkeypatch.setattr(settings, "deepseek_api_key", "sk-deepseek-secret")

    with TestClient(app) as client:
        unauth = client.get("/ai/providers/status")
        assert unauth.status_code in {401, 403}

        response = client.get("/ai/providers/status", headers=_headers(client))
        assert response.status_code == 200
        body = response.json()
        alias = client.get("/api/ai/providers/status", headers=_headers(client))
        assert alias.status_code == 200
        assert alias.json()["evidence_only_available"] is True
        assert body["evidence_only_available"] is True
        assert body["ark_vision_configured"] is True
        assert body["openai_compatible_vision_configured"] is True
        assert body["deepseek_text_configured"] is True
        assert "api_key" not in body
        payload = json.dumps(body)
        assert "sk-ark-secret" not in payload
        assert "sk-openai-secret" not in payload
        assert "sk-deepseek-secret" not in payload


def test_guard_cannot_patch_admin_settings() -> None:
    with TestClient(app) as client:
        response = client.patch(
            "/settings",
            headers=_guard_headers(client),
            json={"cooldown_sec": 30},
        )
        assert response.status_code == 403
