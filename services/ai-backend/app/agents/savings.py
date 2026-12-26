"""Agent 5 — Savings Coach: Hedef ve zorunlu gider odaklı tasarruf farkındalık önerileri."""

import json
from typing import Any

from app.agents.common import build_completed_trace, handle_agent_llm_error
from app.agents.state import AnalysisState, SavingsOutput
from app.llm.base import LLMProvider, LLMProviderError
from app.llm.retry import generate_structured_with_retry
from app.prompts.pii import sha256_redacted
from app.prompts.savings import PROMPT_VERSION, SYSTEM_PROMPT


def run_savings_agent(state: AnalysisState, provider: LLMProvider) -> dict[str, Any]:
    """Metrikler, riskler ve varsa Critic geri bildirimiyle tasarruf önerileri üretir."""
    if state.metrics is None:
        return {
            "current_step": "savings",
            "status": "failed",
            "errors": [*state.errors, "savings:MISSING_METRICS"],
        }

    is_revision = bool(state.critic_feedback)
    next_revision_count = state.revision_count + 1 if is_revision else state.revision_count

    payload = json.dumps(
        {
            "metrics": state.metrics.model_dump(mode="json"),
            "analysis_summary": state.analysis.summary_tr if state.analysis else "",
            "risk_flags": [f.model_dump(mode="json") for f in state.risk.flags]
            if state.risk
            else [],
            "critic_feedback": state.critic_feedback,
        },
        ensure_ascii=False,
    )
    input_hash = sha256_redacted(payload)

    try:
        result = generate_structured_with_retry(
            provider=provider,
            system_prompt=SYSTEM_PROMPT,
            user_payload=payload,
            response_model=SavingsOutput,
            model_profile="savings",
        )
    except LLMProviderError as exc:
        return handle_agent_llm_error(
            state,
            agent_name="savings",
            provider=provider,
            input_hash=input_hash,
            prompt_version=PROMPT_VERSION,
            exc=exc,
        )

    trace = build_completed_trace(
        "savings",
        result,
        input_hash=input_hash,
        prompt_version=PROMPT_VERSION,
    )
    return {
        "savings": result.parsed,
        "revision_count": next_revision_count,
        "current_step": "savings",
        "status": "running",
        "traces": [*state.traces, trace],
    }
