"""Agent 1 — Extraction: Doğal dilden yapılandırılmış gelir, gider ve hedef çıkarımı."""

from typing import Any

from app.agents.common import build_completed_trace, handle_agent_llm_error
from app.agents.state import AnalysisState, ExtractionOutput
from app.llm.base import LLMProvider, LLMProviderError
from app.llm.retry import generate_structured_with_retry
from app.prompts.extraction import PROMPT_VERSION, SYSTEM_PROMPT, build_extraction_payload
from app.prompts.pii import detect_prompt_injection, sha256_redacted, strip_pii


def run_extraction_agent(state: AnalysisState, provider: LLMProvider) -> dict[str, Any]:
    """PII maskeleme ve prompt-injection kontrolü sonrası çıkarım ajanını çalıştırır."""
    redacted_text, pii_categories = strip_pii(state.raw_text)
    redacted_clarifications = [strip_pii(item)[0] for item in state.clarifications]
    injection_detected = detect_prompt_injection(redacted_text) or any(
        detect_prompt_injection(item) for item in redacted_clarifications
    )

    payload = build_extraction_payload(redacted_text, redacted_clarifications or None)
    input_hash = sha256_redacted(payload)

    try:
        result = generate_structured_with_retry(
            provider=provider,
            system_prompt=SYSTEM_PROMPT,
            user_payload=payload,
            response_model=ExtractionOutput,
            model_profile="extraction",
        )
    except LLMProviderError as exc:
        return handle_agent_llm_error(
            state,
            agent_name="extraction",
            provider=provider,
            input_hash=input_hash,
            prompt_version=PROMPT_VERSION,
            exc=exc,
        )

    extracted = result.parsed
    combined_injection = injection_detected or extracted.prompt_injection_detected
    normalized_output = extracted.model_copy(
        update={"prompt_injection_detected": combined_injection}
    )

    questions = list(normalized_output.clarification_required)
    for item in normalized_output.items:
        if item.needs_clarification and item.clarification_question:
            if item.clarification_question not in questions:
                questions.append(item.clarification_question)
        elif item.currency is None:
            missing_cur = (
                f"'{item.description}' kalemi için para birimi belirtilmedi; lütfen doğrulayın."
            )
            if missing_cur not in questions:
                questions.append(missing_cur)
        elif item.amount_minor is None:
            missing_amt = f"'{item.description}' kalemi için tutar belirtilmedi; lütfen doğrulayın."
            if missing_amt not in questions:
                questions.append(missing_amt)

    if not normalized_output.items and not normalized_output.goals and not questions:
        questions.append(
            "Metinden gelir, gider veya tasarruf hedefi çıkarılamadı. Lütfen detay ekleyin."
        )

    trace = build_completed_trace(
        "extraction",
        result,
        input_hash=input_hash,
        prompt_version=PROMPT_VERSION,
    )
    next_status = "needs_input" if questions else "running"

    return {
        "redacted_text": redacted_text,
        "redacted_pii_categories": pii_categories,
        "prompt_injection_detected": combined_injection,
        "extraction": normalized_output,
        "clarification_questions": questions,
        "current_step": "extraction",
        "status": next_status,
        "traces": [*state.traces, trace],
    }
