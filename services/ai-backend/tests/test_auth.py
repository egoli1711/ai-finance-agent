"""Faz 2 JWT kimlik doğrulama ve `/api/v1/auth/me` entegrasyon testleri."""

from collections.abc import Generator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import app
from app.security.auth import SupabaseJWTVerifier, get_jwt_verifier

SYNTHETIC_SUPABASE_URL = "https://synthetic-project.supabase.invalid"
SYNTHETIC_ISSUER = f"{SYNTHETIC_SUPABASE_URL}/auth/v1"
SYNTHETIC_EMAIL = "qa-synthetic-user@example.invalid"


@dataclass(frozen=True)
class _InMemorySigningKey:
    key: Any


class _InMemoryJWKClient:
    """Testler için yalnızca bellek içi ortak anahtar döndüren sahte JWKS istemcisi."""

    def __init__(self, keys_by_kid: dict[str, Any]) -> None:
        self._keys_by_kid = keys_by_kid

    def get_signing_key_from_jwt(self, token: str) -> _InMemorySigningKey:
        header = jwt.get_unverified_header(token)
        kid = header.get("kid")
        if not isinstance(kid, str) or kid not in self._keys_by_kid:
            raise jwt.PyJWKClientError("Bilinmeyen anahtar kimliği (kid).")
        return _InMemorySigningKey(key=self._keys_by_kid[kid])


@pytest.fixture
def ephemeral_keys() -> dict[str, Any]:
    """Her test çalıştırmasında geçici ES256 ve RS256 anahtar çiftleri üretir."""
    es_private = ec.generate_private_key(ec.SECP256R1())
    es_wrong_private = ec.generate_private_key(ec.SECP256R1())
    rs_private = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    return {
        "es_private": es_private,
        "es_public": es_private.public_key(),
        "es_wrong_private": es_wrong_private,
        "rs_private": rs_private,
        "rs_public": rs_private.public_key(),
    }


@pytest.fixture
def auth_client(ephemeral_keys: dict[str, Any]) -> Generator[TestClient, None, None]:
    """Geçici bellek içi JWKS doğrulayıcısı ile `TestClient` sağlar."""
    jwk_client = _InMemoryJWKClient(
        keys_by_kid={
            "es256-kid-1": ephemeral_keys["es_public"],
            "rs256-kid-1": ephemeral_keys["rs_public"],
        }
    )
    verifier = SupabaseJWTVerifier(
        supabase_url=SYNTHETIC_SUPABASE_URL,
        audience="authenticated",
        jwk_client=jwk_client,  # type: ignore[arg-type]
    )
    app.dependency_overrides[get_jwt_verifier] = lambda: verifier
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def _make_jwt(
    *,
    private_key: Any,
    algorithm: str,
    kid: str | None = "es256-kid-1",
    sub: str | None = None,
    email: str | None = SYNTHETIC_EMAIL,
    role: str | None = "authenticated",
    aud: str = "authenticated",
    iss: str = SYNTHETIC_ISSUER,
    exp_delta: timedelta = timedelta(minutes=15),
) -> str:
    now = datetime.now(tz=UTC)
    payload: dict[str, Any] = {
        "sub": sub or str(uuid4()),
        "aud": aud,
        "iss": iss,
        "iat": int(now.timestamp()),
        "exp": int((now + exp_delta).timestamp()),
    }
    if email is not None:
        payload["email"] = email
    if role is not None:
        payload["role"] = role

    headers = {"kid": kid} if kid is not None else None
    return jwt.encode(payload, private_key, algorithm=algorithm, headers=headers)


def _assert_standard_error_envelope(
    response: Any,
    *,
    expected_status: int,
    expected_code: str,
) -> dict[str, Any]:
    assert response.status_code == expected_status
    request_id = response.headers.get("X-Request-ID")
    assert isinstance(request_id, str)
    assert UUID(request_id).version == 4

    body = response.json()
    assert set(body.keys()) == {"error"}
    error = body["error"]
    assert set(error.keys()) == {"code", "message", "request_id", "details"}
    assert error["code"] == expected_code
    assert isinstance(error["message"], str) and len(error["message"]) > 0
    assert error["request_id"] == request_id
    assert isinstance(error["details"], list)
    assert "Traceback" not in response.text
    assert isinstance(error, dict)
    return error


def test_auth_me_returns_200_for_valid_es256_and_rs256_tokens(
    auth_client: TestClient,
    ephemeral_keys: dict[str, Any],
) -> None:
    """Geçerli ES256 ve RS256 JWT için GET /api/v1/auth/me 200 döndürmelidir."""
    es_user_id = str(uuid4())
    es_token = _make_jwt(
        private_key=ephemeral_keys["es_private"],
        algorithm="ES256",
        kid="es256-kid-1",
        sub=es_user_id,
    )
    es_res = auth_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {es_token}"},
    )
    assert es_res.status_code == 200
    assert es_res.json() == {
        "user_id": es_user_id,
        "email": SYNTHETIC_EMAIL,
        "role": "authenticated",
    }

    rs_user_id = str(uuid4())
    rs_token = _make_jwt(
        private_key=ephemeral_keys["rs_private"],
        algorithm="RS256",
        kid="rs256-kid-1",
        sub=rs_user_id,
    )
    rs_res = auth_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {rs_token}"},
    )
    assert rs_res.status_code == 200
    assert rs_res.json() == {
        "user_id": rs_user_id,
        "email": SYNTHETIC_EMAIL,
        "role": "authenticated",
    }


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": ""},
        {"Authorization": "Basic c3ludGhldGljOnBhc3M="},
        {"Authorization": "Bearer not-a-jwt"},
        {"Authorization": "Bearer a.b"},
    ],
)
def test_auth_me_returns_401_on_missing_or_malformed_authorization_header(
    auth_client: TestClient,
    headers: dict[str, str],
) -> None:
    """Eksik veya bozuk Authorization başlığı standart ErrorResponse ile 401 döndürmelidir."""
    response = auth_client.get("/api/v1/auth/me", headers=headers)
    _assert_standard_error_envelope(
        response,
        expected_status=401,
        expected_code="UNAUTHORIZED",
    )
    assert response.headers.get("WWW-Authenticate") == "Bearer"


def test_auth_me_returns_401_for_expired_token(
    auth_client: TestClient,
    ephemeral_keys: dict[str, Any],
) -> None:
    """Süresi dolmuş JWT standart ErrorResponse ile 401 döndürmelidir."""
    expired_token = _make_jwt(
        private_key=ephemeral_keys["es_private"],
        algorithm="ES256",
        kid="es256-kid-1",
        exp_delta=timedelta(minutes=-5),
    )
    response = auth_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    _assert_standard_error_envelope(
        response,
        expected_status=401,
        expected_code="UNAUTHORIZED",
    )


def test_auth_me_returns_401_when_signed_by_wrong_key(
    auth_client: TestClient,
    ephemeral_keys: dict[str, Any],
) -> None:
    """Yanlış özel anahtarla imzalanmış JWT standart ErrorResponse ile 401 döndürmelidir."""
    wrong_key_token = _make_jwt(
        private_key=ephemeral_keys["es_wrong_private"],
        algorithm="ES256",
        kid="es256-kid-1",
    )
    response = auth_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {wrong_key_token}"},
    )
    _assert_standard_error_envelope(
        response,
        expected_status=401,
        expected_code="UNAUTHORIZED",
    )


def test_auth_me_rejects_hs256_algorithm_downgrade_with_401(
    auth_client: TestClient,
) -> None:
    """HS256 algoritma düşürme (downgrade) denemesi 401 ile reddedilmelidir."""
    hs256_token = _make_jwt(
        private_key="synthetic-symmetric-secret-for-downgrade-test",
        algorithm="HS256",
        kid="es256-kid-1",
    )
    response = auth_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {hs256_token}"},
    )
    _assert_standard_error_envelope(
        response,
        expected_status=401,
        expected_code="UNAUTHORIZED",
    )


@pytest.mark.parametrize("invalid_role", ["anon", "service_role", "admin", ""])
def test_auth_me_rejects_non_authenticated_role_with_401(
    auth_client: TestClient,
    ephemeral_keys: dict[str, Any],
    invalid_role: str,
) -> None:
    """`role != 'authenticated'` değerine sahip JWT 401 ile reddedilmelidir."""
    token = _make_jwt(
        private_key=ephemeral_keys["es_private"],
        algorithm="ES256",
        kid="es256-kid-1",
        role=invalid_role,
    )
    response = auth_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    _assert_standard_error_envelope(
        response,
        expected_status=401,
        expected_code="UNAUTHORIZED",
    )


def test_auth_me_returns_503_when_supabase_url_is_unset() -> None:
    """`supabase_url` tanımlı olmadığında 503 (`AUTH_NOT_CONFIGURED`) döndürmelidir."""
    app.dependency_overrides[get_settings] = lambda: Settings(supabase_url=None)
    try:
        client = TestClient(app)
        response = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer synthetic.placeholder.token"},
        )
        _assert_standard_error_envelope(
            response,
            expected_status=503,
            expected_code="AUTH_NOT_CONFIGURED",
        )
    finally:
        app.dependency_overrides.clear()
