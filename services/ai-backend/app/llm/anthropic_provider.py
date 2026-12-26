"""Opsiyonel Anthropic Messages API adaptörü (`ANTHROPIC_API_KEY` yoksa başlangıcı engellemez)."""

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
    ProviderConfigError,
    ProviderName,
    ProviderTimeoutError,
    ProviderTransientError,
    SchemaValidationError,
    StructuredLLMResult,
    calculate_token_cost_usd,
    strip_json_code_fence,
    validate_model_id,
)
from app.llm.ollama_provider import _raise_for_status

T = TypeVar("T", bound=BaseModel)

_MESSAGES_URL = "https://api.anthropic.com/v1/messages"
_ANTHROPIC_VERSION = "2023-06-01"

DEFAULT_CLAUDE_MODELS: dict[ModelProfile, str] = {
    "extraction": "claude-haiku-5-5",
    "categorization": "claude-haiku-5-5",
    "analysis": "claude-sonnet-5-6",
    "risk": "claude-sonnet-5-6",
    "savings": "claude-sonnet-5-6",
    "critic": "claude-haiku-5-5",
    "report": "claude-haiku-5-5",
}

_CLAUDE_RATES: dict[str, tuple[Decimal, Decimal, Decimal | None]] = {
    "claude-haiku-5-5": (Decimal("0.10"), Decimal("0.50"), None),
    "claude-sonnet-5-6": (Decimal("2.00"), Decimal("10.00"), Decimal("0.10")),
    "claude-opus-5-6": (Decimal("4.00"), Decimal("20.00"), Decimal("0.20")),
    "claude-fable-5-2": (Decimal("8.00"), Decimal("40.00"), Decimal("0.20")),
}


def _resolve_claude_model_id(profile: ModelProfile) -> str:
    env_key = f"CLAUDE_MODEL_{profile.upper()}"
    return validate_model_id(os.getenv(env_key, DEFAULT_CLAUDE_MODELS[profile]), "anthropic")


class AnthropicProvider:
    """Anthropic Messages API (`/v1/messages`) için opsiyonel pluggable adaptör."""

    name: ProviderName = "anthropic"

    def __init__(
        self,
        settings: Settings,
        *,
        client: httpx.Client | None = None,
    ) -> None:
        api_key = (
            settings.anthropic_api_key.get_secret_value().strip()
            if settings.anthropic_api_key
            else ""
        )
        if not api_key:
            raise ProviderConfigError(
                "ANTHROPIC_API_KEY tanımlanmadığından Anthropic sağlayıcısı başlatılamadı.",
                provider=self.name,
            )
        self._api_key = api_key
        self._client = client
        for profile in DEFAULT_CLAUDE_MODELS:
            _resolve_claude_model_id(profile)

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
        model_id = _resolve_claude_model_id(model_profile)
        schema_json = json.dumps(response_model.model_json_schema(), ensure_ascii=False)
        body = {
            "model": model_id,
            "max_tokens": max_output_tokens,
            "system": (
                f"{system_prompt}\n\n"
                f"Yalnızca aşağıdaki JSON Şemasına uyan geçerli JSON nesnesi döndür:\n{schema_json}"
            ),
            "messages": [{"role": "user", "content": user_payload}],
        }
        headers = {
            "x-api-key": self._api_key,
            "anthropic-version": _ANTHROPIC_VERSION,
            "content-type": "application/json",
        }
        started = time.perf_counter()

        try:
            if self._client is not None:
                response = self._client.post(
                    _MESSAGES_URL, headers=headers, json=body, timeout=timeout_s
                )
            else:
                with httpx.Client(timeout=timeout_s) as client:
                    response = client.post(_MESSAGES_URL, headers=headers, json=body)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError(
                "Anthropic isteği zaman aşımına uğradı.",
                provider=self.name,
                model_id=model_id,
            ) from exc
        except httpx.RequestError as exc:
            raise ProviderTransientError(
                "Anthropic API bağlantı hatası.",
                provider=self.name,
                model_id=model_id,
            ) from exc

        latency_ms = max(0, int((time.perf_counter() - started) * 1000))
        _raise_for_status(response, self.name, model_id)

        try:
            data = response.json()
            content = data.get("content", [])
            raw_text = "".join(
                str(block.get("text", ""))
                for block in content
                if isinstance(block, dict) and block.get("type") == "text"
            )
        except (ValueError, TypeError, AttributeError) as exc:
            raise SchemaValidationError(
                "Anthropic yanıt zarfı geçersiz.",
                provider=self.name,
                model_id=model_id,
                validation_summary=type(exc).__name__,
            ) from exc

        if not raw_text.strip():
            raise SchemaValidationError(
                "Anthropic boş içerik döndürdü.",
                provider=self.name,
                model_id=model_id,
                validation_summary="empty_response",
            )

        try:
            parsed = response_model.model_validate_json(strip_json_code_fence(raw_text))
        except (ValidationError, json.JSONDecodeError) as exc:
            summary = (
                f"{exc.error_count()} validation error(s)"
                if isinstance(exc, ValidationError)
                else type(exc).__name__
            )
            raise SchemaValidationError(
                "Anthropic yanıtı Pydantic şemasına uymuyor.",
                provider=self.name,
                model_id=model_id,
                validation_summary=summary,
            ) from exc

        usage = data.get("usage", {}) if isinstance(data, dict) else {}
        input_tokens = int(usage.get("input_tokens", 0) or 0)
        output_tokens = int(usage.get("output_tokens", 0) or 0)
        cached_tokens = int(usage.get("cache_read_input_tokens", 0) or 0)

        rates = _CLAUDE_RATES.get(model_id)
        cost = (
            calculate_token_cost_usd(
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cached_tokens=cached_tokens,
                input_rate_per_million=rates[0],
                output_rate_per_million=rates[1],
                cached_rate_per_million=rates[2],
            )
            if rates is not None
            else Decimal("0")
        )

        return StructuredLLMResult(
            parsed=parsed,
            provider=self.name,
            model_id=model_id,
            input_tokens=max(0, input_tokens),
            output_tokens=max(0, output_tokens),
            cached_tokens=max(0, cached_tokens),
            latency_ms=latency_ms,
            estimated_cost_usd=cost,
        )
