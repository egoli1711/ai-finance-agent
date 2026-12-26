"""Çok ajanlı analiz işi ve öneri yönetimi için Pydantic v2 şemaları."""

from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.prompts.base import DISCLAIMER_TR
from app.schemas.common import CurrencyCode
from app.schemas.finance import CategoryTotalDTO, RiskSeverity, TransactionType

CriticDecision = Literal["approved", "needs_revision", "needs_user_clarification"]
DifficultyLevel = Literal["easy", "medium", "hard"]

AnalysisJobStatus = Literal[
    "queued",
    "running",
    "needs_input",
    "completed",
    "failed",
    "cancelled",
]
AnalysisInputType = Literal["free_text", "csv", "manual"]
RecommendationStatus = Literal["pending", "accepted", "rejected", "deferred"]


class AnalysisCreateRequest(BaseModel):
    """Yeni çok ajanlı finans analiz isteği."""

    model_config = ConfigDict(extra="forbid")

    raw_text: str = Field(min_length=3, max_length=20000)
    currency: CurrencyCode = "TRY"
    period_start: date | None = None
    period_end: date | None = None
    input_type: AnalysisInputType = "free_text"
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)
    clarifications: list[str] = Field(default_factory=list, max_length=20)
    save_extracted_transactions: bool = False

    @field_validator("raw_text")
    @classmethod
    def _strip_raw_text(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise ValueError("Analiz metni en az 3 karakter olmalıdır.")
        return cleaned


class AnalysisClarificationRequest(BaseModel):
    """`needs_input` durumundaki analiz işine ek açıklama gönderme isteği."""

    model_config = ConfigDict(extra="forbid")

    answers: list[str] = Field(min_length=1, max_length=20)
    save_extracted_transactions: bool = False

    @field_validator("answers")
    @classmethod
    def _clean_answers(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value if item.strip()]
        if not cleaned:
            raise ValueError("En az bir açıklama metni girilmelidir.")
        return cleaned


class ExtractedItemDTO(BaseModel):
    """Doğal dil girdisinden çıkarılan işlem veya hedef önizleme öğesi."""

    item_id: str
    type: TransactionType | Literal["saving_goal"]
    description: str
    amount_minor: int | None = None
    currency: CurrencyCode | None = None
    occurred_date: str | None = None
    category_slug: str | None = None
    is_approximate: bool = False
    duplicate_candidate: bool = False
    confidence: str = "0.00"
    needs_review: bool = False


class AnalysisSummaryDTO(BaseModel):
    """Deterministik Finance Engine finansal özet DTO'su."""

    total_income_minor: int
    total_expense_minor: int
    total_debt_payment_minor: int
    total_saving_minor: int
    net_cashflow_minor: int
    savings_rate_percent: str | None = None
    debt_to_income_percent: str | None = None


class AnalysisInsightDTO(BaseModel):
    """Kanıt metriğine bağlı tekil analiz gözlemi."""

    title: str
    observation: str
    interpretation: str
    metric_ref: str


class AnalysisRiskDTO(BaseModel):
    """Kanıta dayalı tekil risk/dikkat bulgusu."""

    code: str
    severity: RiskSeverity
    evidence: str
    message_tr: str


class RecommendationDTO(BaseModel):
    """Tasarruf koçu öneri DTO'su."""

    id: UUID | None = None
    title: str
    rationale: str
    action: str
    estimated_impact_minor: int | None = None
    difficulty: DifficultyLevel = "medium"
    priority: int = Field(default=3, ge=1, le=5)
    target_date: str | None = None
    user_status: RecommendationStatus = "pending"


class AnalysisQualityDTO(BaseModel):
    """Critic/QA kalite kontrol sonucu."""

    critic_status: CriticDecision | None = None
    needs_user_review: bool = True
    issues: list[str] = Field(default_factory=list)


class AgentTraceDTO(BaseModel):
    """Gizlilik güvenli ajan çalıştırma telemetrisi."""

    agent_name: str
    model_provider: str
    model_id: str
    status: str
    latency_ms: int = Field(ge=0)
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    estimated_cost_usd: str = "0"


class AnalysisErrorDTO(BaseModel):
    """Standartlaştırılmış analiz hatası öğesi."""

    code: str
    message: str


class AnalysisJobDTO(BaseModel):
    """Frontend shared-contracts ile uyumlu analiz işi yanıt modeli."""

    job_id: UUID
    status: AnalysisJobStatus
    currency: CurrencyCode
    period_start: str | None = None
    period_end: str | None = None
    clarification_questions: list[str] = Field(default_factory=list)
    extracted_items: list[ExtractedItemDTO] = Field(default_factory=list)
    summary: AnalysisSummaryDTO | None = None
    categories: list[CategoryTotalDTO] = Field(default_factory=list)
    insights: list[AnalysisInsightDTO] = Field(default_factory=list)
    risks: list[AnalysisRiskDTO] = Field(default_factory=list)
    recommendations: list[RecommendationDTO] = Field(default_factory=list)
    quality: AnalysisQualityDTO | None = None
    report_summary: str | None = None
    traces: list[AgentTraceDTO] = Field(default_factory=list)
    errors: list[AnalysisErrorDTO] = Field(default_factory=list)
    disclaimer: str = DISCLAIMER_TR
    created_at: str


class RecommendationUpdateRequest(BaseModel):
    """Kullanıcı öneri karar durumu güncelleme isteği."""

    model_config = ConfigDict(extra="forbid")

    user_status: RecommendationStatus
