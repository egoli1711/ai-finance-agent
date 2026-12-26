"""Google Gemini API (`google-genai` SDK) sağlayıcı adaptörü — ADR-011 Free Tier."""

import json
import os
import time
from decimal import Decimal
from typing import Any, TypeVar

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from pydantic import BaseModel, ValidationError

from app.core.config import Settings
from app.llm.base import (
    LLMProviderError,
    ModelProfile,
    ProviderAuthError,
    ProviderConfigError,
    ProviderName,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderTransientError,
    SchemaValidationError,
    StructuredLLMResult,
    parse_retry_after_header,
    strip_json_code_fence,
    validate_model_id,
)

T = TypeVar("T", bound=BaseModel)

DEFAULT_GEMINI_MODELS: dict[ModelProfile, str] = {
    "extraction": "gemini-3.8-flash",
    "categorization": "gemini-3.8-flash",
    "analysis": "gemini-helium",
    "risk": "gemini-3.8-flash",
    "savings": "gemini-helium",
    "critic": "gemini-3.8-flash",
    "report": "gemini-3.8-flash",
}

_GEMINI_MODEL_ENV_VARS: dict[ModelProfile, str] = {
    "extraction": "GEMINI_MODEL_EXTRACTION",
    "categorization": "GEMINI_MODEL_CATEGORIZATION",
    "analysis": "GEMINI_MODEL_ANALYSIS",
    "risk": "GEMINI_MODEL_RISK",
    "savings": "GEMINI_MODEL_SAVINGS",
    "critic": "GEMINI_MODEL_CRITIC",
    "report": "GEMINI_MODEL_REPORT",
}


def _resolve_gemini_model_id(
    profile: ModelProfile,
    overrides: dict[ModelProfile, str] | None,
) -> str:
    if overrides and profile in overrides:
        return validate_model_id(overrides[profile], "gemini")
    env_var = _GEMINI_MODEL_ENV_VARS[profile]
    raw_model = os.getenv(env_var, DEFAULT_GEMINI_MODELS[profile])
    return validate_model_id(raw_model, "gemini")


def _extract_retry_after_from_api_error(exc: genai_errors.APIError) -> float | None:
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None)
    if headers is None:
        return None
    value = headers.get("retry-after") or headers.get("Retry-After")
    return parse_retry_after_header(str(value) if value is not None else None)


def _map_api_error(exc: genai_errors.APIError, model_id: str) -> LLMProviderError:
    status_code = getattr(exc, "code", None)
    if status_code in (401, 403):
        return ProviderAuthError(
            "Gemini API kimlik doğrulama veya yetki hatası.",
            provider="gemini",
            model_id=model_id,
        )
    if status_code == 404:
        return ProviderConfigError(
            f"Gemini model kimliği bulunamadı veya erişilemiyor: {model_id}",
            provider="gemini",
            model_id=model_id,
        )
    if status_code == 429:
        return ProviderRateLimitError(
            "Gemini API kota/hız limiti (429) aşıldı.",
            provider="gemini",
            model_id=model_id,
            retry_after_s=_extract_retry_after_from_api_error(exc),
        )
    if status_code in (408, 504):
        return ProviderTimeoutError(
            "Gemini API zaman aşımı.",
            provider="gemini",
            model_id=model_id,
        )
    if isinstance(status_code, int) and status_code >= 500:
        return ProviderTransientError(
            f"Gemini API geçici sunucu hatası ({status_code}).",
            provider="gemini",
            model_id=model_id,
        )
    return ProviderConfigError(
        f"Gemini API istek/yapılandırma hatası ({status_code}).",
        provider="gemini",
        model_id=model_id,
    )


class GeminiProvider:
    """Resmî `google-genai` SDK üzerinden yapılandırılmış JSON üreten adaptör."""

    name: ProviderName = "gemini"

    def __init__(
        self,
        settings: Settings,
        *,
        model_overrides: dict[ModelProfile, str] | None = None,
        client: Any | None = None,
    ) -> None:
        api_key = (
            settings.google_api_key.get_secret_value().strip() if settings.google_api_key else ""
        )
        if client is None and not api_key:
            raise ProviderConfigError(
                "GOOGLE_API_KEY tanımlanmadığından Gemini sağlayıcısı başlatılamadı.",
                provider=self.name,
            )
        self._api_key = api_key
        self._model_overrides = model_overrides
        self._injected_client = client
        # Tüm profil model ID'lerini erken doğrula; deprecated ID sessizce geçmesin.
        for profile in DEFAULT_GEMINI_MODELS:
            _resolve_gemini_model_id(profile, model_overrides)

    def _build_client(self, timeout_s: float) -> Any:
        if self._injected_client is not None:
            return self._injected_client
        timeout_ms = int(max(1.0, timeout_s) * 1000)
        return genai.Client(
            api_key=self._api_key,
            http_options=genai_types.HttpOptions(timeout=timeout_ms),
        )

    def generate_structured(
        self,
        system_prompt: str,
        user_payload: str,
        response_model: type[T],
        model_profile: ModelProfile,
        *,
        timeout_s: float = 30.0,
        max_output_tokens: int = 2048,
    ) -> StructuredLLMResult[T]:
        model_id = _resolve_gemini_model_id(model_profile, self._model_overrides)
        client = self._build_client(timeout_s)
        config = genai_types.GenerateContentConfig(
            system_instruction=system_prompt,
            response_mime_type="application/json",
            response_schema=response_model,
            max_output_tokens=max_output_tokens,
            temperature=0.1,
        )

        started = time.perf_counter()
        try:
            response = client.models.generate_content(
                model=model_id,
                contents=user_payload,
                config=config,
            )
        except genai_errors.APIError as exc:
            raise _map_api_error(exc, model_id) from exc
        except (httpx.TimeoutException, TimeoutError) as exc:
            raise ProviderTimeoutError(
                "Gemini API isteği zaman aşımına uğradı.",
                provider=self.name,
                model_id=model_id,
            ) from exc
        except (httpx.RequestError, ConnectionError) as exc:
            raise ProviderTransientError(
                "Gemini API bağlantı hatası.",
                provider=self.name,
                model_id=model_id,
            ) from exc

        latency_ms = max(0, int((time.perf_counter() - started) * 1000))
        raw_text = getattr(response, "text", None)
        if not isinstance(raw_text, str) or not raw_text.strip():
            raise SchemaValidationError(
                "Gemini API boş yanıt döndürdü.",
                provider=self.name,
                model_id=model_id,
                validation_summary="empty_response",
            )

        cleaned = strip_json_code_fence(raw_text)
        try:
            parsed = response_model.model_validate_json(cleaned)
        except (ValidationError, json.JSONDecodeError) as exc:
            summary = f"{type(exc).__name__}"
            if isinstance(exc, ValidationError):
                summary = f"{exc.error_count()} validation error(s)"
            raise SchemaValidationError(
                "Gemini yanıtı Pydantic şemasına uymuyor.",
                provider=self.name,
                model_id=model_id,
                validation_summary=summary,
            ) from exc

        usage = getattr(response, "usage_metadata", None)
        input_tokens = int(getattr(usage, "prompt_token_count", 0) or 0)
        output_tokens = int(getattr(usage, "candidates_token_count", 0) or 0)
        cached_tokens = int(getattr(usage, "cached_content_token_count", 0) or 0)

        return StructuredLLMResult(
            parsed=parsed,
            provider=self.name,
            model_id=model_id,
            input_tokens=max(0, input_tokens),
            output_tokens=max(0, output_tokens),
            cached_tokens=max(0, cached_tokens),
            latency_ms=latency_ms,
            # Google AI Studio Free Tier ($0) — ADR-011
            estimated_cost_usd=Decimal("0"),
        )
