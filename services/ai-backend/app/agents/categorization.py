"""Agent 2 — Categorization: İşlemleri 16 standart Türkçe kategori slug'ına eşler."""

import json
from decimal import Decimal
from typing import Any

from app.agents.common import build_completed_trace, handle_agent_llm_error
from app.agents.state import AnalysisState, CategorizationOutput, CategorizedItem
from app.llm.base import LLMProvider, LLMProviderError
from app.llm.retry import generate_structured_with_retry
from app.prompts.categorization import PROMPT_VERSION, SYSTEM_PROMPT
from app.prompts.pii import sha256_redacted

_LOW_CONFIDENCE_THRESHOLD = Decimal("0.65")


def run_categorization_agent(state: AnalysisState, provider: LLMProvider) -> dict[str, Any]:
    """Çıkarılmış işlemleri standart kategori sözlüğüne göre sınıflandırır."""
    if state.extraction is None:
        return {
            "current_step": "categorization",
            "status": "failed",
            "errors": [*state.errors, "categorization:MISSING_EXTRACTION"],
        }

    items_payload = [
        {
            "temp_id": item.temp_id,
            "type": item.type,
            "description": item.description,
            "amount_raw": item.amount_raw,
            "is_approximate": item.is_approximate,
        }
        for item in state.extraction.items
    ]
    payload = json.dumps({"items": items_payload}, ensure_ascii=False)
    input_hash = sha256_redacted(payload)

    try:
        result = generate_structured_with_retry(
            provider=provider,
            system_prompt=SYSTEM_PROMPT,
            user_payload=payload,
            response_model=CategorizationOutput,
            model_profile="categorization",
        )
    except LLMProviderError as exc:
        return handle_agent_llm_error(
            state,
            agent_name="categorization",
            provider=provider,
            input_hash=input_hash,
            prompt_version=PROMPT_VERSION,
            exc=exc,
        )

    original_by_id = {item.temp_id: item for item in state.extraction.items}
    enforced_items: list[CategorizedItem] = []
    for cat_item in result.parsed.items:
        orig = original_by_id.get(cat_item.temp_id)
        safe_desc = orig.description if orig is not None else cat_item.description
        safe_type = orig.type if orig is not None else cat_item.type
        if cat_item.confidence < _LOW_CONFIDENCE_THRESHOLD:
            enforced_items.append(
                cat_item.model_copy(
                    update={
                        "description": safe_desc,
                        "type": safe_type,
                        "category_slug": "diger",
                        "needs_review": True,
                    }
                )
            )
        else:
            enforced_items.append(
                cat_item.model_copy(update={"description": safe_desc, "type": safe_type})
            )

    trace = build_completed_trace(
        "categorization",
        result,
        input_hash=input_hash,
        prompt_version=PROMPT_VERSION,
    )
    return {
        "categorization": CategorizationOutput(items=enforced_items),
        "current_step": "categorization",
        "status": "running",
        "traces": [*state.traces, trace],
    }
