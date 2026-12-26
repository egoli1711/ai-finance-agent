"""Agent 7 — Report Builder: Doğrulanmış analizden nihai Türkçe rapor özeti üretir."""

import json
from typing import Any

from app.agents.common import build_completed_trace, handle_agent_llm_error
from app.agents.state import AnalysisState, AnalysisStatus, ReportSummaryOutput
from app.llm.base import LLMProvider, LLMProviderError
from app.llm.retry import generate_structured_with_retry
from app.prompts.base import DISCLAIMER_TR, MISSING_PRIOR_PERIOD_NOTE_TR
from app.prompts.pii import sha256_redacted
from app.prompts.report import PROMPT_VERSION, SYSTEM_PROMPT


def run_report_agent(state: AnalysisState, provider: LLMProvider) -> dict[str, Any]:
    """Deterministik metrikler ve Critic onaylı çıktılardan nihai rapor özetini üretir."""
    if state.metrics is None:
        return {
            "current_step": "report",
            "status": "failed",
            "errors": [*state.errors, "report:MISSING_METRICS"],
        }

    payload = json.dumps(
        {
            "metrics": state.metrics.model_dump(mode="json"),
            "analysis": state.analysis.model_dump(mode="json") if state.analysis else None,
            "risk": state.risk.model_dump(mode="json") if state.risk else None,
            "savings": state.savings.model_dump(mode="json") if state.savings else None,
            "critic": state.critic.model_dump(mode="json") if state.critic else None,
        },
        ensure_ascii=False,
    )
    input_hash = sha256_redacted(payload)

    try:
        result = generate_structured_with_retry(
            provider=provider,
            system_prompt=SYSTEM_PROMPT,
            user_payload=payload,
            response_model=ReportSummaryOutput,
            model_profile="report",
        )
    except LLMProviderError as exc:
        return handle_agent_llm_error(
            state,
            agent_name="report",
            provider=provider,
            input_hash=input_hash,
            prompt_version=PROMPT_VERSION,
            exc=exc,
        )

    raw_report = result.parsed
    limitations = list(raw_report.limitations_tr)
    if state.metrics.period_comparison is None and MISSING_PRIOR_PERIOD_NOTE_TR not in limitations:
        limitations.append(MISSING_PRIOR_PERIOD_NOTE_TR)

    if state.critic is not None and state.critic.status == "needs_revision":
        for issue in state.critic.issues:
            note = f"Denetim notu: {issue}"
            if note not in limitations:
                limitations.append(note)

    disclaimer = raw_report.disclaimer_tr.strip()
    if DISCLAIMER_TR not in disclaimer:
        disclaimer = f"{DISCLAIMER_TR} {disclaimer}".strip() if disclaimer else DISCLAIMER_TR

    final_report = raw_report.model_copy(
        update={
            "limitations_tr": limitations,
            "disclaimer_tr": disclaimer,
        }
    )
    final_status: AnalysisStatus = (
        "needs_review"
        if state.critic is not None and state.critic.status == "needs_revision"
        else "completed"
    )
    trace = build_completed_trace(
        "report",
        result,
        input_hash=input_hash,
        prompt_version=PROMPT_VERSION,
    )
    return {
        "report": final_report,
        "current_step": "report",
        "status": final_status,
        "traces": [*state.traces, trace],
    }
