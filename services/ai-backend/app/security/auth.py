"""Supabase Auth asimetrik JWT doğrulama ve FastAPI kimlik bağımlılıkları."""

import logging
from collections.abc import Sequence
from functools import lru_cache
from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from pydantic import BaseModel, ConfigDict

from app.core.config import Settings, get_settings

logger = logging.getLogger("ai_finance_backend.auth")

ALLOWED_JWT_ALGORITHMS: tuple[str, ...] = ("ES256", "RS256", "EdDSA")
_DEFAULT_JWKS_TIMEOUT_SECONDS = 5.0
_bearer_scheme = HTTPBearer(auto_error=False)


class AuthenticatedUser(BaseModel):
    """Doğrulanmış Supabase Auth JWT üzerinden türetilen salt okunur kullanıcı kimliği."""

    model_config = ConfigDict(frozen=True)

    user_id: UUID
    email: str | None = None
    role: str = "authenticated"


class AuthNotConfiguredError(HTTPException):
    """Supabase kimlik doğrulama ayarları eksik/geçersiz olduğunda 503 döndüren hata."""

    error_code: str = "AUTH_NOT_CONFIGURED"

    def __init__(
        self,
        detail: str = "Kimlik doğrulama servisi henüz yapılandırılmadı.",
    ) -> None:
        super().__init__(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=detail,
        )


class JWTVerificationError(Exception):
    """JWT imza, süre, issuer, audience veya claim doğrulaması başarısız olduğunda fırlatılır."""


class AuthServiceUnavailableError(Exception):
    """Supabase JWKS uç noktasına geçici olarak ulaşılamadığında fırlatılır."""


def _unauthorized(message: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=message,
        headers={"WWW-Authenticate": "Bearer"},
    )


def _normalize_supabase_url(supabase_url: str) -> str:
    normalized = supabase_url.strip().rstrip("/")
    parsed = urlsplit(normalized)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.netloc
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("SUPABASE_URL geçerli bir http/https taban URL'si olmalıdır.")
    return normalized


class SupabaseJWTVerifier:
    """Supabase JWKS uç noktasıyla asimetrik JWT doğrulaması yapan sınıf.

    Yalnızca asimetrik algoritmaları (`ES256`, `RS256`, `EdDSA`) kabul eder;
    `HS256` ve `none` algoritmaları güvenlik nedeniyle reddedilir.
    Yetkilendirme kararlarında `user_metadata` asla kullanılmaz.
    """

    def __init__(
        self,
        supabase_url: str,
        audience: str = "authenticated",
        algorithms: Sequence[str] = ALLOWED_JWT_ALGORITHMS,
        jwk_client: PyJWKClient | None = None,
    ) -> None:
        normalized_url = _normalize_supabase_url(supabase_url)
        normalized_audience = audience.strip()
        if not normalized_audience:
            raise ValueError("JWT audience boş olamaz.")

        validated_algorithms = tuple(alg for alg in algorithms if alg in ALLOWED_JWT_ALGORITHMS)
        if not validated_algorithms:
            raise ValueError("En az bir izin verilen asimetrik JWT algoritması belirtilmelidir.")

        self.supabase_url = normalized_url
        self.issuer = f"{normalized_url}/auth/v1"
        self.jwks_url = f"{self.issuer}/.well-known/jwks.json"
        self.audience = normalized_audience
        self.algorithms = validated_algorithms
        self._jwk_client = jwk_client or PyJWKClient(
            self.jwks_url,
            cache_keys=True,
            timeout=_DEFAULT_JWKS_TIMEOUT_SECONDS,
        )

    def verify_token(self, token: str) -> AuthenticatedUser:
        """Bearer JWT'yi doğrular ve `AuthenticatedUser` döndürür.

        Ham token, payload veya e-posta hiçbir koşulda loglanmaz.
        """
        candidate = token.strip()
        if not candidate:
            raise JWTVerificationError("Kimlik doğrulama token'ı eksik.")

        try:
            header = jwt.get_unverified_header(candidate)
        except jwt.PyJWTError as exc:
            raise JWTVerificationError("Geçersiz kimlik doğrulama token'ı.") from exc

        alg = header.get("alg")
        if not isinstance(alg, str) or alg not in self.algorithms:
            raise JWTVerificationError("Desteklenmeyen veya geçersiz token algoritması.")

        try:
            signing_key = self._jwk_client.get_signing_key_from_jwt(candidate)
        except jwt.PyJWKClientConnectionError as exc:
            raise AuthServiceUnavailableError(
                "Kimlik doğrulama anahtar servisine şu anda ulaşılamıyor."
            ) from exc
        except (jwt.PyJWKClientError, jwt.PyJWTError) as exc:
            raise JWTVerificationError("Kimlik doğrulama anahtarı doğrulanamadı.") from exc

        try:
            payload = jwt.decode(
                candidate,
                signing_key.key,
                algorithms=list(self.algorithms),
                audience=self.audience,
                issuer=self.issuer,
                options={"require": ["exp", "sub", "aud", "iss"]},
            )
        except jwt.ExpiredSignatureError as exc:
            raise JWTVerificationError("Oturum token süresi dolmuş.") from exc
        except jwt.PyJWTError as exc:
            raise JWTVerificationError("Geçersiz kimlik doğrulama token'ı.") from exc

        raw_sub = payload.get("sub")
        if not isinstance(raw_sub, str) or not raw_sub.strip():
            raise JWTVerificationError("Token kullanıcı kimliği (sub) eksik.")
        try:
            user_id = UUID(raw_sub.strip())
        except ValueError as exc:
            raise JWTVerificationError("Token kullanıcı kimliği (sub) geçersiz.") from exc

        raw_role = payload.get("role")
        if raw_role is None:
            role = "authenticated"
        elif isinstance(raw_role, str) and raw_role.strip():
            role = raw_role.strip()
        else:
            raise JWTVerificationError("Token rol bilgisi geçersiz.")

        if role != "authenticated":
            raise JWTVerificationError("Yetkisiz token rolü.")

        raw_email = payload.get("email")
        email = raw_email.strip() if isinstance(raw_email, str) and raw_email.strip() else None

        return AuthenticatedUser(user_id=user_id, email=email, role=role)


@lru_cache(maxsize=4)
def _get_cached_verifier(supabase_url: str, audience: str) -> SupabaseJWTVerifier:
    return SupabaseJWTVerifier(supabase_url=supabase_url, audience=audience)


SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_jwt_verifier(settings: SettingsDep) -> SupabaseJWTVerifier:
    """FastAPI bağımlılığı olarak önbelleklenmiş `SupabaseJWTVerifier` döndürür."""
    raw_url = settings.supabase_url
    if raw_url is None or not raw_url.strip():
        raise AuthNotConfiguredError()

    audience = settings.supabase_jwt_audience.strip() or "authenticated"
    try:
        return _get_cached_verifier(raw_url.strip().rstrip("/"), audience)
    except ValueError as exc:
        logger.error("invalid_supabase_url_config exc_type=%s", type(exc).__name__)
        raise AuthNotConfiguredError(
            detail="Kimlik doğrulama servisi yapılandırması geçersiz."
        ) from exc


VerifierDep = Annotated[SupabaseJWTVerifier, Depends(get_jwt_verifier)]
CredentialsDep = Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)]


def get_current_user(
    credentials: CredentialsDep,
    verifier: VerifierDep,
) -> AuthenticatedUser:
    """Doğrulanmış Bearer JWT üzerinden aktif kullanıcı kimliğini çözer.

    `PyJWKClient` senkron HTTP kullandığı için threadpool üzerinde çalışması amacıyla
    bu bağımlılık bilinçli olarak senkron (`def`) tanımlanmıştır.
    """
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials.strip()
    ):
        raise _unauthorized("Kimlik doğrulama gerekli.")

    try:
        return verifier.verify_token(credentials.credentials)
    except JWTVerificationError as exc:
        logger.debug("jwt_verification_failed exc_type=%s", type(exc).__name__)
        raise _unauthorized(str(exc)) from exc
    except AuthServiceUnavailableError as exc:
        logger.warning("jwks_unavailable exc_type=%s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
