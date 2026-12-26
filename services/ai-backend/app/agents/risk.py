"""Agent 4 — Risk & Anomaly: Kanıta dayalı risk sinyallerini yorumlar."""

import json
from typing import Any

from app.agents.common import build_completed_trace, handle_agent_llm_error
from app.agents.state import AnalysisState, RiskFlag, RiskOutput
from app.llm.base import LLMProvider, LLMProviderError
from app.llm.retry import generate_structured_with_retry
from app.prompts.pii import sha256_redacted
from app.prompts.risk import PROMPT_VERSION, SYSTEM_PROMPT


def run_risk_agent(state: AnalysisState, provider: LLMProvider) -> dict[str, Any]:
    """Deterministik risk sinyallerini tekrar etmeden, kanıtlarıyla özetler."""
    if state.metrics is None:
        return {
            "current_step": "risk",
            "status": "failed",
            "errors": [*state.errors, "risk:MISSING_METRICS"],
        }

    payload = json.dumps(
        {
            "metrics": state.metrics.model_dump(mode="json"),
            "duplicate_candidate_ids": state.metrics.duplicate_candidate_ids,
        },
        ensure_ascii=False,
    )
    input_hash = sha256_redacted(payload)

    try:
        result = generate_structured_with_retry(
            provider=provider,
            system_prompt=SYSTEM_PROMPT,
            user_payload=payload,
            response_model=RiskOutput,
            model_profile="risk",
        )
    except LLMProviderError as exc:
        return handle_agent_llm_error(
            state,
            agent_name="risk",
            provider=provider,
            input_hash=input_hash,
            prompt_version=PROMPT_VERSION,
            exc=exc,
        )

    deduped_flags: list[RiskFlag] = []
    seen_keys: set[tuple[str, str]] = set()
    for flag in result.parsed.flags:
        key = (flag.code, flag.evidence_metric)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        deduped_flags.append(flag)

    trace = build_completed_trace(
        "risk",
        result,
        input_hash=input_hash,
        prompt_version=PROMPT_VERSION,
    )
    return {
        "risk": RiskOutput(summary_tr=result.parsed.summary_tr, flags=deduped_flags),
        "current_step": "risk",
        "status": "running",
        "traces": [*state.traces, trace],
    }
