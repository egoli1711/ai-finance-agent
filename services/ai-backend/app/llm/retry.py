"""LLM çağrıları için sınırlı backoff + tekil şema onarım retry mekanizması."""

import random
import time
from collections.abc import Callable

from pydantic import BaseModel

from app.llm.base import (
    LLMProvider,
    ModelProfile,
    ProviderAuthError,
    ProviderConfigError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderTransientError,
    SchemaValidationError,
    StructuredLLMResult,
)


def _compute_backoff_delay(
    attempt_index: int,
    *,
    base_delay_s: float,
    max_delay_s: float,
    retry_after_s: float | None,
    jitter_fn: Callable[[float, float], float],
) -> float:
    if retry_after_s is not None:
        return min(max_delay_s, max(0.0, retry_after_s))
    exp_delay = min(max_delay_s, base_delay_s * (2**attempt_index))
    jitter = jitter_fn(0.0, min(0.25 * exp_delay, 1.0)) if exp_delay > 0 else 0.0
    return min(max_delay_s, max(0.0, exp_delay + jitter))


def execute_with_retry[T: BaseModel](
    operation: Callable[[str | None], StructuredLLMResult[T]],
    *,
    max_retries: int = 2,
    max_schema_repairs: int = 1,
    base_delay_s: float = 0.5,
    max_delay_s: float = 10.0,
    sleep_fn: Callable[[float], None] = time.sleep,
    jitter_fn: Callable[[float, float], float] = random.uniform,
) -> StructuredLLMResult[T]:
    """Hata sınıfına göre kontrollü retry uygular.

    Kurallar:
      - `ProviderAuthError` / `ProviderConfigError`: SIFIR retry, anında fırlatılır.
      - `ProviderRateLimitError` (429), `ProviderTimeoutError`, `ProviderTransientError` (5xx/ağ):
        en fazla `max_retries` (varsayılan 2) kez exponential backoff + jitter ile tekrarlanır.
      - `SchemaValidationError`: en fazla `max_schema_repairs` (varsayılan 1) kez şema onarım
        ipucuyla tekrarlanır.
    """
    transient_attempts = 0
    schema_repairs_used = 0
    repair_hint: str | None = None

    while True:
        try:
            return operation(repair_hint)
        except (ProviderAuthError, ProviderConfigError):
            raise
        except SchemaValidationError as exc:
            if schema_repairs_used >= max_schema_repairs:
                raise
            schema_repairs_used += 1
            summary = exc.validation_summary or "JSON şeması doğrulanamadı."
            repair_hint = (
                "Önceki yanıt beklenen JSON şemasına uymadı. "
                f"Şema özeti: {summary} "
                "Yalnızca geçerli JSON döndür ve tüm zorunlu alanları eksiksiz doldur."
            )
        except (ProviderRateLimitError, ProviderTimeoutError, ProviderTransientError) as exc:
            if transient_attempts >= max_retries:
                raise
            retry_after = exc.retry_after_s if isinstance(exc, ProviderRateLimitError) else None
            delay_s = _compute_backoff_delay(
                transient_attempts,
                base_delay_s=base_delay_s,
                max_delay_s=max_delay_s,
                retry_after_s=retry_after,
                jitter_fn=jitter_fn,
            )
            transient_attempts += 1
            if delay_s > 0:
                sleep_fn(delay_s)


def generate_structured_with_retry[T: BaseModel](
    provider: LLMProvider,
    system_prompt: str,
    user_payload: str,
    response_model: type[T],
    model_profile: ModelProfile,
    *,
    timeout_s: float = 30.0,
    max_output_tokens: int = 2048,
    max_retries: int = 2,
    max_schema_repairs: int = 1,
    base_delay_s: float = 0.5,
    max_delay_s: float = 10.0,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> StructuredLLMResult[T]:
    """`LLMProvider.generate_structured` çağrısını retry politikasıyla yürütür."""

    def _call(repair_hint: str | None) -> StructuredLLMResult[T]:
        payload = user_payload if repair_hint is None else f"{user_payload}\n\n{repair_hint}"
        return provider.generate_structured(
            system_prompt=system_prompt,
            user_payload=payload,
            response_model=response_model,
            model_profile=model_profile,
            timeout_s=timeout_s,
            max_output_tokens=max_output_tokens,
        )

    return execute_with_retry(
        _call,
        max_retries=max_retries,
        max_schema_repairs=max_schema_repairs,
        base_delay_s=base_delay_s,
        max_delay_s=max_delay_s,
        sleep_fn=sleep_fn,
    )
