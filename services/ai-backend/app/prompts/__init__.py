"""Sürümlü prompt şablonları, yönetici kayıt defteri ve PII/güvenlik yardımcıları."""

from dataclasses import dataclass

from app.prompts import (
    analysis,
    base,
    categorization,
    critic,
    extraction,
    report,
    risk,
    savings,
)
from app.prompts.base import (
    COMMON_SYSTEM_PROMPT,
    DISCLAIMER_TR,
    MISSING_PRIOR_PERIOD_NOTE_TR,
    PROMPT_VERSION,
    SEEDED_CATEGORY_LABELS_TR,
    SEEDED_CATEGORY_SLUGS,
    CategorySlug,
)
from app.prompts.pii import (
    detect_prompt_injection,
    sha256_redacted,
    strip_pii,
    wrap_untrusted_user_data,
)


@dataclass(frozen=True, slots=True)
class PromptSpec:
    """Sürümlü tekil ajan prompt tanımı."""

    name: str
    version: str
    system_prompt: str


PROMPT_REGISTRY: dict[str, PromptSpec] = {
    "base": PromptSpec("base", base.PROMPT_VERSION, COMMON_SYSTEM_PROMPT),
    "extraction": PromptSpec("extraction", extraction.PROMPT_VERSION, extraction.SYSTEM_PROMPT),
    "categorization": PromptSpec(
        "categorization", categorization.PROMPT_VERSION, categorization.SYSTEM_PROMPT
    ),
    "analysis": PromptSpec("analysis", analysis.PROMPT_VERSION, analysis.SYSTEM_PROMPT),
    "risk": PromptSpec("risk", risk.PROMPT_VERSION, risk.SYSTEM_PROMPT),
    "savings": PromptSpec("savings", savings.PROMPT_VERSION, savings.SYSTEM_PROMPT),
    "critic": PromptSpec("critic", critic.PROMPT_VERSION, critic.SYSTEM_PROMPT),
    "report": PromptSpec("report", report.PROMPT_VERSION, report.SYSTEM_PROMPT),
}


def get_prompt_spec(name: str) -> PromptSpec:
    """Ada göre sürümlü prompt tanımını döndürür."""
    if name not in PROMPT_REGISTRY:
        raise KeyError(f"Tanımsız prompt adı: {name}")
    return PROMPT_REGISTRY[name]


__all__ = [
    "COMMON_SYSTEM_PROMPT",
    "DISCLAIMER_TR",
    "MISSING_PRIOR_PERIOD_NOTE_TR",
    "PROMPT_REGISTRY",
    "PROMPT_VERSION",
    "SEEDED_CATEGORY_LABELS_TR",
    "SEEDED_CATEGORY_SLUGS",
    "CategorySlug",
    "PromptSpec",
    "detect_prompt_injection",
    "get_prompt_spec",
    "sha256_redacted",
    "strip_pii",
    "wrap_untrusted_user_data",
]
