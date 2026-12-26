"""Yerel Ollama (OpenAI uyumlu endpoint) sağlayıcı adaptörü — %100 ücretsiz/çevrimdışı."""

import json
import os
import time
from decimal import Decimal
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import Settings
from app.llm.base import (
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


class OllamaProvider:
    """`{OLLAMA_BASE_URL}/chat/completions` üzerinden yapılandırılmış JSON üreten adaptör."""

    name: ProviderName = "ollama"

    def __init__(
        self,
        settings: Settings,
        *,
        client: httpx.Client | None = None,
    ) -> None:
        self._base_url = settings.ollama_base_url.rstrip("/")
        if not self._base_url:
            raise ProviderConfigError(
                "OLLAMA_BASE_URL tanımlanmalıdır.",
                provider=self.name,
            )
        self._default_model = validate_model_id(settings.ollama_model, self.name)
        self._client = client

    def _resolve_model(self, profile: ModelProfile) -> str:
        env_key = f"OLLAMA_MODEL_{profile.upper()}"
        return validate_model_id(os.getenv(env_key, self._default_model), self.name)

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
        model_id = self._resolve_model(model_profile)
        schema_json = json.dumps(response_model.model_json_schema(), ensure_ascii=False)
        enriched_system = (
            f"{system_prompt}\n\n"
            f"Yalnızca aşağıdaki JSON Şemasına uyan geçerli JSON nesnesi döndür:\n{schema_json}"
        )
        body = {
            "model": model_id,
            "messages": [
                {"role": "system", "content": enriched_system},
                {"role": "user", "content": user_payload},
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0.1,
            "max_tokens": max_output_tokens,
            "stream": False,
        }
        url = f"{self._base_url}/chat/completions"
        started = time.perf_counter()

        try:
            if self._client is not None:
                response = self._client.post(url, json=body, timeout=timeout_s)
            else:
                with httpx.Client(timeout=timeout_s) as client:
                    response = client.post(url, json=body)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError(
                "Ollama isteği zaman aşımına uğradı.",
                provider=self.name,
                model_id=model_id,
            ) from exc
        except httpx.RequestError as exc:
            raise ProviderTransientError(
                "Ollama servisine bağlanılamadı.",
                provider=self.name,
                model_id=model_id,
            ) from exc

        latency_ms = max(0, int((time.perf_counter() - started) * 1000))
        _raise_for_status(response, self.name, model_id)

        try:
            data = response.json()
            raw_content = data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise SchemaValidationError(
                "Ollama yanıt zarfı geçersiz.",
                provider=self.name,
                model_id=model_id,
                validation_summary=type(exc).__name__,
            ) from exc

        if not isinstance(raw_content, str) or not raw_content.strip():
            raise SchemaValidationError(
                "Ollama boş içerik döndürdü.",
                provider=self.name,
                model_id=model_id,
                validation_summary="empty_response",
            )

        cleaned = strip_json_code_fence(raw_content)
        try:
            parsed = response_model.model_validate_json(cleaned)
        except (ValidationError, json.JSONDecodeError) as exc:
            summary = (
                f"{exc.error_count()} validation error(s)"
                if isinstance(exc, ValidationError)
                else type(exc).__name__
            )
            raise SchemaValidationError(
                "Ollama yanıtı Pydantic şemasına uymuyor.",
                provider=self.name,
                model_id=model_id,
                validation_summary=summary,
            ) from exc

        usage = data.get("usage", {}) if isinstance(data, dict) else {}
        input_tokens = int(usage.get("prompt_tokens", 0) or 0)
        output_tokens = int(usage.get("completion_tokens", 0) or 0)

        return StructuredLLMResult(
            parsed=parsed,
            provider=self.name,
            model_id=model_id,
            input_tokens=max(0, input_tokens),
            output_tokens=max(0, output_tokens),
            cached_tokens=0,
            latency_ms=latency_ms,
            estimated_cost_usd=Decimal("0"),
        )


def _raise_for_status(response: httpx.Response, provider: ProviderName, model_id: str) -> None:
    status = response.status_code
    if 200 <= status < 300:
        return
    if status in (401, 403):
        raise ProviderAuthError(
            f"{provider} kimlik doğrulama hatası.",
            provider=provider,
            model_id=model_id,
        )
    if status == 404:
        raise ProviderConfigError(
            f"{provider} model veya endpoint bulunamadı: {model_id}",
            provider=provider,
            model_id=model_id,
        )
    if status == 429:
        retry_after = parse_retry_after_header(response.headers.get("retry-after"))
        raise ProviderRateLimitError(
            f"{provider} kota/hız limiti (429) aşıldı.",
            provider=provider,
            model_id=model_id,
            retry_after_s=retry_after,
        )
    if status in (408, 504):
        raise ProviderTimeoutError(
            f"{provider} zaman aşımı ({status}).",
            provider=provider,
            model_id=model_id,
        )
    if status >= 500:
        raise ProviderTransientError(
            f"{provider} geçici sunucu hatası ({status}).",
            provider=provider,
            model_id=model_id,
        )
    raise ProviderConfigError(
        f"{provider} istek hatası ({status}).",
        provider=provider,
        model_id=model_id,
    )
