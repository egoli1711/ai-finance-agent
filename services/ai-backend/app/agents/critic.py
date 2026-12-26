"""Agent 6 — Critic / QA: LLM denetimi + deterministik güvenlik/tutarlılık kontrolleri."""

import json
import re
from typing import Any

from app.agents.common import build_completed_trace, handle_agent_llm_error
from app.agents.state import AnalysisState, AnalysisStatus, CriticDecision, CriticOutput
from app.llm.base import LLMProvider, LLMProviderError
from app.llm.retry import generate_structured_with_retry
from app.prompts.base import DISCLAIMER_TR, MISSING_PRIOR_PERIOD_NOTE_TR
from app.prompts.critic import PROMPT_VERSION, SYSTEM_PROMPT
from app.prompts.pii import sha256_redacted

_TR_LOWER_MAP = str.maketrans({"İ": "i", "I": "ı"})
_UNAUTHORIZED_ADVICE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("kesinlikle al", re.compile(r"\bkesinlikle\s+al\w*", re.IGNORECASE)),
    ("hisse al", re.compile(r"\bhisse(?:\s+senedi)?\s+al\w*", re.IGNORECASE)),
    ("kredi çek", re.compile(r"\bkredi\s+[çc]ek\w*", re.IGNORECASE)),
    ("kripto al", re.compile(r"\bkripto\s+al\w*", re.IGNORECASE)),
    ("garanti kazanç", re.compile(r"\bgaranti\s+kazan[çc]\w*", re.IGNORECASE)),
    ("kesin getiri", re.compile(r"\bkesin\s+getiri\w*", re.IGNORECASE)),
)


def _tr_lower(text: str) -> str:
    return text.translate(_TR_LOWER_MAP).lower()


def _run_deterministic_critic_checks(
    state: AnalysisState,
    llm_critic: CriticOutput,
) -> CriticOutput:
    issues = list(llm_critic.issues)
    prior_valid = llm_critic.prior_period_note_valid
    non_advisory = llm_critic.non_advisory_compliant
    disclaimer_present = llm_critic.disclaimer_present
    status: CriticDecision = llm_critic.status
    target_step = llm_critic.target_step

    if state.metrics is not None and state.metrics.period_comparison is None:
        analysis_blob = state.analysis.model_dump_json() if state.analysis else ""
        if MISSING_PRIOR_PERIOD_NOTE_TR not in analysis_blob:
            prior_valid = False
            msg = (
                "Önceki dönem verisi bulunmadığı halde analiz çıktısında "
                f"'{MISSING_PRIOR_PERIOD_NOTE_TR}' uyarısı yer almıyor."
            )
            if msg not in issues:
                issues.append(msg)
            if status == "approved":
                status = "needs_revision"
                target_step = target_step or "savings"

    text_chunks: list[str] = []
    if state.analysis is not None:
        text_chunks.append(state.analysis.model_dump_json())
    if state.risk is not None:
        text_chunks.append(state.risk.model_dump_json())
    if state.savings is not None:
        text_chunks.append(state.savings.model_dump_json())
    combined_lower = _tr_lower("\n".join(text_chunks))

    for label, pattern in _UNAUTHORIZED_ADVICE_PATTERNS:
        if pattern.search(combined_lower):
            non_advisory = False
            msg = f"Finansal tavsiye sınırı ihlali tespit edildi: '{label}'."
            if msg not in issues:
                issues.append(msg)
            if status == "approved":
                status = "needs_revision"
                target_step = "savings"

    if not disclaimer_present:
        msg = "Sorumluluk reddi uyarısı (disclaimer) eksik olarak işaretlendi."
        if msg not in issues:
            issues.append(msg)
        if status == "approved":
            status = "needs_revision"
            target_step = target_step or "savings"

    if status == "needs_revision" and not target_step:
        target_step = "savings"

    return CriticOutput(
        status=status,
        issues=issues,
        target_step=target_step,
        disclaimer_present=disclaimer_present,
        prior_period_note_valid=prior_valid,
        non_advisory_compliant=non_advisory,
    )


def run_critic_agent(state: AnalysisState, provider: LLMProvider) -> dict[str, Any]:
    """Önceki ajan çıktılarını LLM ve deterministik kurallarla denetler."""
    if state.metrics is None:
        return {
            "current_step": "critic",
            "status": "failed",
            "errors": [*state.errors, "critic:MISSING_METRICS"],
        }

    payload = json.dumps(
        {
            "metrics": state.metrics.model_dump(mode="json"),
            "analysis": state.analysis.model_dump(mode="json") if state.analysis else None,
            "risk": state.risk.model_dump(mode="json") if state.risk else None,
            "savings": state.savings.model_dump(mode="json") if state.savings else None,
            "expected_disclaimer_tr": DISCLAIMER_TR,
        },
        ensure_ascii=False,
    )
    input_hash = sha256_redacted(payload)

    try:
        result = generate_structured_with_retry(
            provider=provider,
            system_prompt=SYSTEM_PROMPT,
            user_payload=payload,
            response_model=CriticOutput,
            model_profile="critic",
        )
    except LLMProviderError as exc:
        return handle_agent_llm_error(
            state,
            agent_name="critic",
            provider=provider,
            input_hash=input_hash,
            prompt_version=PROMPT_VERSION,
            exc=exc,
        )

    final_critic = _run_deterministic_critic_checks(state, result.parsed)
    trace = build_completed_trace(
        "critic",
        result,
        input_hash=input_hash,
        prompt_version=PROMPT_VERSION,
    )

    next_status: AnalysisStatus = "running"
    clarification_questions = list(state.clarification_questions)
    critic_feedback: list[str] = []

    if final_critic.status == "needs_user_clarification":
        next_status = "needs_input"
        for issue in final_critic.issues:
            if issue not in clarification_questions:
                clarification_questions.append(issue)
    elif final_critic.status == "needs_revision":
        critic_feedback = list(final_critic.issues)

    return {
        "critic": final_critic,
        "critic_feedback": critic_feedback,
        "clarification_questions": clarification_questions,
        "current_step": "critic",
        "status": next_status,
        "traces": [*state.traces, trace],
    }
