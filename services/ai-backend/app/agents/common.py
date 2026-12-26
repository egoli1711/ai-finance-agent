"""Ajan düğümleri için ortak izleme (trace) ve güvenli hata yönetimi yardımcıları."""

from typing import Any

from app.agents.state import AgentRunTrace, AnalysisState, AnalysisStatus
from app.llm.base import LLMProvider, LLMProviderError, SchemaValidationError, StructuredLLMResult


def build_completed_trace(
    agent_name: str,
    result: StructuredLLMResult[Any],
    *,
    input_hash: str,
    prompt_version: str,
) -> AgentRunTrace:
    """Başarılı bir LLM çağrısından gizlilik güvenli `AgentRunTrace` kaydı oluşturur."""
    return AgentRunTrace(
        agent_name=agent_name,
        model_provider=result.provider,
        model_id=result.model_id,
        status="completed",
        input_hash=input_hash,
        latency_ms=result.latency_ms,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        cached_tokens=result.cached_tokens,
        estimated_cost_usd=result.estimated_cost_usd,
        prompt_version=prompt_version,
    )


def handle_agent_llm_error(
    state: AnalysisState,
    *,
    agent_name: str,
    provider: LLMProvider,
    input_hash: str,
    prompt_version: str,
    exc: LLMProviderError,
) -> dict[str, Any]:
    """LLM hatasını ham veri/gizli bilgi sızdırmadan duruma ve trace listesine kaydeder."""
    trace = AgentRunTrace(
        agent_name=agent_name,
        model_provider=provider.name,
        model_id=exc.model_id or "unknown",
        status="failed",
        input_hash=input_hash,
        latency_ms=0,
        input_tokens=0,
        output_tokens=0,
        cached_tokens=0,
        prompt_version=prompt_version,
        error_code=exc.code,
    )
    next_status: AnalysisStatus = (
        "needs_review" if isinstance(exc, SchemaValidationError) else "failed"
    )
    sanitized_error = f"{agent_name}:{exc.code}"
    return {
        "current_step": agent_name,
        "status": next_status,
        "traces": [*state.traces, trace],
        "errors": [*state.errors, sanitized_error],
    }
