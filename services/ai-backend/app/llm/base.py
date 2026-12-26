"""Sağlayıcı bağımsız LLM adaptör sözleşmesi, istisnalar ve yardımcı araçlar."""

import re
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal, Protocol, TypeVar

from pydantic import BaseModel, ConfigDict, Field

ModelProfile = Literal[
    "extraction",
    "categorization",
    "analysis",
    "risk",
    "savings",
    "critic",
    "report",
]

ProviderName = Literal["gemini", "ollama", "mock", "openai", "anthropic"]

T = TypeVar("T", bound=BaseModel)

# Deprecated veya kullanılmaması kararlaştırılan model kimlikleri (API_STRATEGY.md).
DISALLOWED_MODEL_IDS: frozenset[str] = frozenset(
    {
        "gemini-4-argon",
        "gemini-2.5-pro",
        "gemini-2.5-flash",
        "gpt-3.5-turbo",
        "gpt-4",
        "gpt-4-turbo",
        "o1",
        "o3-mini",
        "o4-mini",
        "claude-opus-3",
        "claude-3-5-sonnet",
        "claude-3-5-haiku",
        "claude-3-7-sonnet",
    }
)

_CODE_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL | re.IGNORECASE)
_ONE_MILLION = Decimal("1000000")
_SIX_PLACES = Decimal("0.000001")
_VALID_MODEL_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{1,127}$")


class LLMProviderError(Exception):
    """Tüm LLM adaptör hataları için temel sınıf."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "LLM_PROVIDER_ERROR",
        provider: ProviderName | None = None,
        model_id: str | None = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.provider = provider
        self.model_id = model_id
        self.retryable = retryable


class ProviderConfigError(LLMProviderError):
    """Eksik anahtar, geçersiz sağlayıcı veya geçersiz/deprecated model ID (retry yapılmaz)."""

    def __init__(
        self,
        message: str,
        *,
        provider: ProviderName | None = None,
        model_id: str | None = None,
    ) -> None:
        super().__init__(
            message,
            code="MODEL_CONFIG_ERROR",
            provider=provider,
            model_id=model_id,
            retryable=False,
        )


class ProviderAuthError(LLMProviderError):
    """401/403 kimlik doğrulama veya yetkilendirme hatası (retry yapılmaz)."""

    def __init__(
        self,
        message: str,
        *,
        provider: ProviderName | None = None,
        model_id: str | None = None,
    ) -> None:
        super().__init__(
            message,
            code="PROVIDER_AUTH_ERROR",
            provider=provider,
            model_id=model_id,
            retryable=False,
        )


class ProviderRateLimitError(LLMProviderError):
    """429 kota/hız limiti hatası (retry_after_s dikkate alınarak sınırlı retry)."""

    def __init__(
        self,
        message: str,
        *,
        provider: ProviderName | None = None,
        model_id: str | None = None,
        retry_after_s: float | None = None,
    ) -> None:
        super().__init__(
            message,
            code="PROVIDER_RATE_LIMIT",
            provider=provider,
            model_id=model_id,
            retryable=True,
        )
        self.retry_after_s = retry_after_s


class ProviderTimeoutError(LLMProviderError):
    """İstek zaman aşımı hatası (sınırlı retry)."""

    def __init__(
        self,
        message: str,
        *,
        provider: ProviderName | None = None,
        model_id: str | None = None,
    ) -> None:
        super().__init__(
            message,
            code="PROVIDER_TIMEOUT",
            provider=provider,
            model_id=model_id,
            retryable=True,
        )


class ProviderTransientError(LLMProviderError):
    """5xx veya geçici ağ hatası (sınırlı retry)."""

    def __init__(
        self,
        message: str,
        *,
        provider: ProviderName | None = None,
        model_id: str | None = None,
    ) -> None:
        super().__init__(
            message,
            code="PROVIDER_TRANSIENT",
            provider=provider,
            model_id=model_id,
            retryable=True,
        )


class SchemaValidationError(LLMProviderError):
    """Bozuk JSON veya Pydantic doğrulama hatası (en fazla 1 schema-repair retry)."""

    def __init__(
        self,
        message: str,
        *,
        provider: ProviderName | None = None,
        model_id: str | None = None,
        validation_summary: str = "",
    ) -> None:
        super().__init__(
            message,
            code="SCHEMA_VALIDATION_ERROR",
            provider=provider,
            model_id=model_id,
            retryable=False,
        )
        self.validation_summary = validation_summary


class StructuredLLMResult[T: BaseModel](BaseModel):
    """Pydantic ile doğrulanmış LLM çıktısı ve izleme/maliyet metaverisi."""

    model_config = ConfigDict(frozen=True)

    parsed: T
    provider: ProviderName
    model_id: str
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    cached_tokens: int = Field(default=0, ge=0)
    latency_ms: int = Field(ge=0)
    estimated_cost_usd: Decimal = Field(default=Decimal("0"))


class LLMProvider(Protocol):
    """Tüm sağlayıcı adaptörlerinin uyguladığı ortak protokol."""

    name: ProviderName

    def generate_structured(
        self,
        system_prompt: str,
        user_payload: str,
        response_model: type[T],
        model_profile: ModelProfile,
        *,
        timeout_s: float = 30.0,
        max_output_tokens: int = 2048,
    ) -> StructuredLLMResult[T]: ...


def validate_model_id(model_id: str, provider: ProviderName) -> str:
    """Boş, geçersiz biçimli veya deprecated model ID'yi açık hatayla reddeder."""
    cleaned = model_id.strip()
    if not cleaned or not _VALID_MODEL_ID_RE.fullmatch(cleaned):
        raise ProviderConfigError(
            f"Geçersiz model kimliği yapılandırması ({provider}).",
            provider=provider,
            model_id=cleaned or None,
        )
    if cleaned.lower() in DISALLOWED_MODEL_IDS:
        raise ProviderConfigError(
            f"Kullanımdan kaldırılmış (deprecated) model kimliği reddedildi: {cleaned}",
            provider=provider,
            model_id=cleaned,
        )
    return cleaned


def strip_json_code_fence(raw_text: str) -> str:
    """Markdown ```json kod bloğu sarmalayıcısı varsa temizler."""
    match = _CODE_FENCE_RE.match(raw_text)
    if match:
        return match.group(1).strip()
    return raw_text.strip()


def parse_retry_after_header(value: str | None) -> float | None:
    """HTTP `Retry-After` saniye başlığını güvenli biçimde çözümler."""
    if value is None:
        return None
    stripped = value.strip()
    if not stripped:
        return None
    try:
        parsed = float(stripped)
    except ValueError:
        return None
    if parsed < 0:
        return 0.0
    return parsed


def calculate_token_cost_usd(
    *,
    input_tokens: int,
    output_tokens: int,
    cached_tokens: int,
    input_rate_per_million: Decimal,
    output_rate_per_million: Decimal,
    cached_rate_per_million: Decimal | None = None,
) -> Decimal:
    """Token kullanımından USD maliyetini `Decimal` ile hesaplar."""
    billable_cached = min(max(cached_tokens, 0), max(input_tokens, 0))
    uncached_input = max(input_tokens - billable_cached, 0)
    effective_cached_rate = (
        cached_rate_per_million if cached_rate_per_million is not None else input_rate_per_million
    )
    total = (
        (Decimal(uncached_input) * input_rate_per_million)
        + (Decimal(billable_cached) * effective_cached_rate)
        + (Decimal(max(output_tokens, 0)) * output_rate_per_million)
    ) / _ONE_MILLION
    return total.quantize(_SIX_PLACES, rounding=ROUND_HALF_UP)
