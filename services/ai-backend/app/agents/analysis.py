"""Agent 3 — Financial Analysis: Deterministik Finance Engine metriklerini yorumlar."""

import json
from typing import Any

from app.agents.common import build_completed_trace, handle_agent_llm_error
from app.agents.state import AnalysisOutput, AnalysisState
from app.llm.base import LLMProvider, LLMProviderError
from app.llm.retry import generate_structured_with_retry
from app.prompts.analysis import PROMPT_VERSION, SYSTEM_PROMPT
from app.prompts.pii import sha256_redacted


def run_analysis_agent(state: AnalysisState, provider: LLMProvider) -> dict[str, Any]:
    """Hesaplanmış metriklerden yeniden hesaplama yapmadan içgörü üretir."""
    if state.metrics is None:
        return {
            "current_step": "analysis",
            "status": "failed",
            "errors": [*state.errors, "analysis:MISSING_METRICS"],
        }

    approx_count = sum(1 for tx in state.finance_transactions if tx.is_approximate)
    payload = json.dumps(
        {
            "metrics": state.metrics.model_dump(mode="json"),
            "transaction_count": len(state.finance_transactions),
            "approximate_item_count": approx_count,
            "has_goals": len(state.goals) > 0,
        },
        ensure_ascii=False,
    )
    input_hash = sha256_redacted(payload)

    try:
        result = generate_structured_with_retry(
            provider=provider,
            system_prompt=SYSTEM_PROMPT,
            user_payload=payload,
            response_model=AnalysisOutput,
            model_profile="analysis",
        )
    except LLMProviderError as exc:
        return handle_agent_llm_error(
            state,
            agent_name="analysis",
            provider=provider,
            input_hash=input_hash,
            prompt_version=PROMPT_VERSION,
            exc=exc,
        )

    trace = build_completed_trace(
        "analysis",
        result,
        input_hash=input_hash,
        prompt_version=PROMPT_VERSION,
    )
    return {
        "analysis": result.parsed,
        "current_step": "analysis",
        "status": "running",
        "traces": [*state.traces, trace],
    }
