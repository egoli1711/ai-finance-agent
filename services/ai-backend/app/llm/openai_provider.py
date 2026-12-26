"""Opsiyonel OpenAI Responses API adaptörü (`OPENAI_API_KEY` yoksa başlangıcı engellemez)."""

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

_RESPONSES_URL = "https://api.openai.com/v1/responses"

DEFAULT_OPENAI_MODELS: dict[ModelProfile, str] = {
    "extraction": "gpt-6-luna",
    "categorization": "gpt-6-luna",
    "analysis": "gpt-6.2-sol",
    "risk": "gpt-6.1-terra",
    "savings": "gpt-6.2-sol",
    "critic": "gpt-6.1-terra",
    "report": "gpt-6.1-terra",
}

_OPENAI_RATES: dict[str, tuple[Decimal, Decimal, Decimal | None]] = {
    "gpt-6-luna": (Decimal("0.10"), Decimal("0.50"), Decimal("0.09")),
    "gpt-6.1-terra": (Decimal("1.00"), Decimal("5.00"), None),
    "gpt-6.2-sol": (Decimal("2.00"), Decimal("10.00"), Decimal("0.10")),
    "gpt-6.3-astra": (Decimal("8.00"), Decimal("40.00"), Decimal("0.40")),
}


def _resolve_openai_model_id(profile: ModelProfile) -> str:
    env_key = f"OPENAI_MODEL_{profile.upper()}"
    return validate_model_id(os.getenv(env_key, DEFAULT_OPENAI_MODELS[profile]), "openai")


def _extract_response_text(data: dict[str, object]) -> str:
    output_text = data.get("output_text")
    if isinstance(output_text, str) and output_text.strip():
        return output_text
    output = data.get("output")
    if isinstance(output, list):
        for item in output:
            if not isinstance(item, dict):
                continue
            content = item.get("content")
            if not isinstance(content, list):
                continue
            for part in content:
                if isinstance(part, dict) and isinstance(part.get("text"), str):
                    text_val = str(part["text"])
                    if text_val.strip():
                        return text_val
    return ""


class OpenAIProvider:
    """OpenAI Responses API (`/v1/responses`) için opsiyonel pluggable adaptör."""

    name: ProviderName = "openai"

    def __init__(
        self,
        settings: Settings,
        *,
        client: httpx.Client | None = None,
    ) -> None:
        api_key = (
            settings.openai_api_key.get_secret_value().strip() if settings.openai_api_key else ""
        )
        if not api_key:
            raise ProviderConfigError(
                "OPENAI_API_KEY tanımlanmadığından OpenAI sağlayıcısı başlatılamadı.",
                provider=self.name,
            )
        self._api_key = api_key
        self._client = client
        for profile in DEFAULT_OPENAI_MODELS:
            _resolve_openai_model_id(profile)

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
        model_id = _resolve_openai_model_id(model_profile)
        schema_json = json.dumps(response_model.model_json_schema(), ensure_ascii=False)
        body = {
            "model": model_id,
            "instructions": f"{system_prompt}\n\nJSON Şeması:\n{schema_json}",
            "input": user_payload,
            "max_output_tokens": max_output_tokens,
            "text": {"format": {"type": "json_object"}},
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        started = time.perf_counter()

        try:
            if self._client is not None:
                response = self._client.post(
                    _RESPONSES_URL, headers=headers, json=body, timeout=timeout_s
                )
            else:
                with httpx.Client(timeout=timeout_s) as client:
                    response = client.post(_RESPONSES_URL, headers=headers, json=body)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError(
                "OpenAI isteği zaman aşımına uğradı.",
                provider=self.name,
                model_id=model_id,
            ) from exc
        except httpx.RequestError as exc:
            raise ProviderTransientError(
                "OpenAI API bağlantı hatası.",
                provider=self.name,
                model_id=model_id,
            ) from exc

        latency_ms = max(0, int((time.perf_counter() - started) * 1000))
        _raise_for_status(response, self.name, model_id)

        try:
            data = response.json()
        except ValueError as exc:
            raise SchemaValidationError(
                "OpenAI yanıt zarfı JSON değil.",
                provider=self.name,
                model_id=model_id,
                validation_summary="invalid_envelope_json",
            ) from exc

        raw_text = _extract_response_text(data) if isinstance(data, dict) else ""
        if not raw_text:
            raise SchemaValidationError(
                "OpenAI boş yanıt döndürdü.",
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
                "OpenAI yanıtı Pydantic şemasına uymuyor.",
                provider=self.name,
                model_id=model_id,
                validation_summary=summary,
            ) from exc

        usage = data.get("usage", {}) if isinstance(data, dict) else {}
        input_tokens = int(usage.get("input_tokens", 0) or 0)
        output_tokens = int(usage.get("output_tokens", 0) or 0)
        details = usage.get("input_tokens_details", {}) if isinstance(usage, dict) else {}
        cached_tokens = (
            int(details.get("cached_tokens", 0) or 0) if isinstance(details, dict) else 0
        )

        rates = _OPENAI_RATES.get(model_id)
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
