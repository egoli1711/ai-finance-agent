"""Faz 1 temel sağlık, istek kimliği ve yapılandırma testleri."""

from datetime import datetime
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings
from app.main import app


def test_health_endpoint_returns_ok_and_request_id() -> None:
    """GET /api/v1/health uç noktası 200, geçerli zaman damgası ve X-Request-ID döndürmelidir."""
    client = TestClient(app)

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    request_id = response.headers.get("X-Request-ID")
    assert request_id is not None
    parsed_uuid = UUID(request_id)
    assert parsed_uuid.version == 4

    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "ai-finance-backend"
    assert payload["version"] == "0.1.0"
    parsed_ts = datetime.fromisoformat(payload["timestamp"])
    assert parsed_ts.tzinfo is not None


def test_request_id_propagation_and_oversized_replacement() -> None:
    """Geçerli X-Request-ID korunmalı, 128 karakteri aşan başlık UUIDv4 ile değiştirilmelidir."""
    client = TestClient(app)

    valid_id = "faz1-qa-req-001"
    valid_res = client.get("/api/v1/health", headers={"X-Request-ID": valid_id})
    assert valid_res.status_code == 200
    assert valid_res.headers.get("X-Request-ID") == valid_id

    oversized_id = "x" * 129
    oversized_res = client.get("/api/v1/health", headers={"X-Request-ID": oversized_id})
    assert oversized_res.status_code == 200
    replaced_id = oversized_res.headers.get("X-Request-ID")
    assert replaced_id is not None
    assert replaced_id != oversized_id
    parsed_uuid = UUID(replaced_id)
    assert parsed_uuid.version == 4


def test_unknown_route_returns_standard_404_envelope_without_stack_trace() -> None:
    """Bilinmeyen uç nokta standart hata zarfıyla 404 dönmeli ve stack trace sızdırmamalıdır."""
    client = TestClient(app)

    response = client.get("/api/v1/does-not-exist")

    assert response.status_code == 404
    header_request_id = response.headers.get("X-Request-ID")
    assert header_request_id is not None

    payload = response.json()
    assert set(payload.keys()) == {"error"}

    error_body = payload["error"]
    assert set(error_body.keys()) == {"code", "message", "request_id", "details"}
    assert error_body["code"] == "NOT_FOUND"
    assert isinstance(error_body["message"], str)
    assert len(error_body["message"]) > 0
    assert error_body["request_id"] == header_request_id
    assert isinstance(error_body["details"], list)

    raw_text = response.text
    assert "Traceback" not in raw_text
    assert 'File "' not in raw_text


def test_settings_defaults_without_api_keys_and_masks_secret_repr(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Settings varsayılan LLM değerlerini korumalı ve SecretStr değerini gizlemelidir."""
    env_keys = [
        "DEFAULT_LLM_PROVIDER",
        "FALLBACK_LLM_PROVIDER",
        "GOOGLE_API_KEY",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "SUPABASE_SECRET_KEY",
        "SUPABASE_SERVICE_ROLE_KEY",
        "API_INTERNAL_SECRET",
    ]
    for key in env_keys:
        monkeypatch.delenv(key, raising=False)

    settings = Settings(_env_file=None)
    assert settings.default_llm_provider == "gemini"
    assert settings.fallback_llm_provider == "ollama"
    assert settings.google_api_key is None
    assert settings.openai_api_key is None
    assert settings.anthropic_api_key is None
    assert settings.supabase_secret_key is None
    assert settings.supabase_service_role_key is None
    assert settings.api_internal_secret is None

    synthetic_token = "synthetic-nonsecret-placeholder-value"
    masked_settings = Settings(google_api_key=SecretStr(synthetic_token))
    rendered = repr(masked_settings)
    assert synthetic_token not in rendered
    assert "SecretStr('**********')" in rendered
