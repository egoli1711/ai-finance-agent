"""7 ajanlı LangGraph iş akışı ve yapılandırılmış ajan çıktıları için Pydantic v2 modelleri."""

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt

from app.finance.models import (
    BudgetInput,
    FinanceMetrics,
    FinanceTransactionInput,
    RiskSeverity,
    SavingsGoalInput,
    TransactionType,
)
from app.llm.base import ProviderName
from app.prompts.base import CategorySlug
from app.schemas.common import CurrencyCode

AnalysisStatus = Literal[
    "queued",
    "running",
    "needs_input",
    "needs_review",
    "completed",
    "failed",
    "cancelled",
]

CriticDecision = Literal["approved", "needs_revision", "needs_user_clarification"]
PriorityLevel = Literal["low", "medium", "high"]
DifficultyLevel = Literal["easy", "medium", "hard"]


class ExtractedItem(BaseModel):
    """Doğal dil girdisinden çıkarılan tekil gelir/gider/borç/tasarruf kalemi."""

    model_config = ConfigDict(extra="forbid")

    temp_id: str = Field(min_length=1)
    type: TransactionType
    description: str = Field(min_length=1)
    amount_raw: str | None = None
    amount_minor: StrictInt | None = Field(default=None, ge=0)
    currency: CurrencyCode | None = None
    occurred_at: date | None = None
    is_approximate: bool = False
    duplicate_candidate: bool = False
    needs_clarification: bool = False
    clarification_question: str | None = None


class ExtractedGoal(BaseModel):
    """Doğal dil girdisinden çıkarılan tasarruf hedefi."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1)
    target_amount_raw: str | None = None
    target_minor: StrictInt | None = Field(default=None, gt=0)
    currency: CurrencyCode | None = None
    horizon_months: StrictInt | None = Field(default=None, gt=0)
    target_date: date | None = None
    is_approximate: bool = False


class ExtractionOutput(BaseModel):
    """Extraction ajanı yapılandırılmış çıktısı."""

    model_config = ConfigDict(extra="forbid")

    items: list[ExtractedItem] = Field(default_factory=list)
    goals: list[ExtractedGoal] = Field(default_factory=list)
    clarification_required: list[str] = Field(default_factory=list)
    prompt_injection_detected: bool = False
    summary_tr: str = ""


class CategorizedItem(BaseModel):
    """Standart Türkçe kategori sözlüğüne eşlenmiş işlem."""

    model_config = ConfigDict(extra="forbid")

    temp_id: str = Field(min_length=1)
    description: str = Field(min_length=1)
    type: TransactionType
    category_slug: CategorySlug
    confidence: Decimal = Field(ge=Decimal("0"), le=Decimal("1"))
    rationale: str = Field(min_length=1)
    needs_review: bool = False


class CategorizationOutput(BaseModel):
    """Categorization ajanı yapılandırılmış çıktısı."""

    model_config = ConfigDict(extra="forbid")

    items: list[CategorizedItem] = Field(default_factory=list)


class InsightItem(BaseModel):
    """Kanıt metriğine bağlı tekil gözlem + yorum çifti."""

    model_config = ConfigDict(extra="forbid")

    evidence_metric: str = Field(min_length=1)
    observation: str = Field(min_length=1)
    interpretation: str = Field(min_length=1)


class AnalysisOutput(BaseModel):
    """Financial Analysis ajanı yapılandırılmış çıktısı."""

    model_config = ConfigDict(extra="forbid")

    summary_tr: str
    insights: list[InsightItem] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    prior_period_available: bool = False


class RiskFlag(BaseModel):
    """Deterministik kanıta dayalı tekil risk/dikkat bulgusu."""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1)
    severity: RiskSeverity
    evidence_metric: str = Field(min_length=1)
    title_tr: str = Field(min_length=1)
    explanation_tr: str = Field(min_length=1)


class RiskOutput(BaseModel):
    """Risk & Anomaly ajanı yapılandırılmış çıktısı."""

    model_config = ConfigDict(extra="forbid")

    summary_tr: str
    flags: list[RiskFlag] = Field(default_factory=list)


class SavingsRecommendation(BaseModel):
    """Uygulanabilir ve ölçülebilir tasarruf/farkındalık önerisi."""

    model_config = ConfigDict(extra="forbid")

    title_tr: str = Field(min_length=1)
    action: str = Field(min_length=1)
    priority: PriorityLevel
    difficulty: DifficultyLevel
    expected_impact: str = Field(min_length=1)
    rationale: str = Field(min_length=1)
    evidence_metric: str | None = None
    estimated_monthly_saving_minor: StrictInt | None = Field(default=None, ge=0)
    goal_link: str | None = None


class SavingsOutput(BaseModel):
    """Savings Coach ajanı yapılandırılmış çıktısı."""

    model_config = ConfigDict(extra="forbid")

    summary_tr: str
    recommendations: list[SavingsRecommendation] = Field(default_factory=list)
    goal_feasibility_note_tr: str | None = None


class CriticOutput(BaseModel):
    """Critic / QA doğrulama ajanı çıktısı."""

    model_config = ConfigDict(extra="forbid")

    status: CriticDecision
    issues: list[str] = Field(default_factory=list)
    target_step: str | None = None
    disclaimer_present: bool = True
    prior_period_note_valid: bool = True
    non_advisory_compliant: bool = True


class ReportSummaryOutput(BaseModel):
    """Report Builder ajanı nihai Türkçe rapor özeti."""

    model_config = ConfigDict(extra="forbid")

    headline_tr: str
    executive_summary_tr: str
    key_highlights_tr: list[str] = Field(default_factory=list)
    action_plan_tr: list[str] = Field(default_factory=list)
    limitations_tr: list[str] = Field(default_factory=list)
    disclaimer_tr: str


class AgentRunTrace(BaseModel):
    """Tekil ajan adımının gizlilik güvenli izleme ve maliyet kaydı."""

    model_config = ConfigDict(frozen=True)

    agent_name: str
    model_provider: ProviderName
    model_id: str
    status: Literal["completed", "failed", "skipped"]
    input_hash: str
    latency_ms: int = Field(ge=0)
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    cached_tokens: int = Field(default=0, ge=0)
    estimated_cost_usd: Decimal = Field(default=Decimal("0"))
    prompt_version: str = "1.0.0"
    error_code: str | None = None


class AnalysisState(BaseModel):
    """LangGraph durum makinesinin tipli ortak durumu."""

    model_config = ConfigDict(extra="forbid")

    job_id: str
    user_id: str
    raw_text: str
    redacted_text: str = ""
    redacted_pii_categories: list[str] = Field(default_factory=list)
    prompt_injection_detected: bool = False
    currency: CurrencyCode = "TRY"
    period_start: date | None = None
    period_end: date | None = None
    reference_date: date | None = None
    clarifications: list[str] = Field(default_factory=list)
    previous_transactions: list[FinanceTransactionInput] | None = None
    budgets: list[BudgetInput] = Field(default_factory=list)
    goals: list[SavingsGoalInput] = Field(default_factory=list)

    status: AnalysisStatus = "running"
    current_step: str = "start"
    clarification_questions: list[str] = Field(default_factory=list)

    extraction: ExtractionOutput | None = None
    categorization: CategorizationOutput | None = None
    finance_transactions: list[FinanceTransactionInput] = Field(default_factory=list)
    metrics: FinanceMetrics | None = None
    analysis: AnalysisOutput | None = None
    risk: RiskOutput | None = None
    savings: SavingsOutput | None = None
    critic: CriticOutput | None = None
    report: ReportSummaryOutput | None = None

    revision_count: int = 0
    critic_feedback: list[str] = Field(default_factory=list)
    traces: list[AgentRunTrace] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
