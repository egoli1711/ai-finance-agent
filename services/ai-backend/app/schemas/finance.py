"""Kategori, işlem, bütçe, hedef ve dashboard özetleri için Pydantic v2 şemaları."""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, StrictInt, field_validator

from app.schemas.common import CurrencyCode

TransactionType = Literal["income", "expense", "debt_payment", "saving"]
RiskSeverity = Literal["info", "low", "medium", "high"]
_TWO_PLACES = Decimal("0.01")


def _serialize_decimal_two_places(value: Decimal) -> str:
    return str(value.quantize(_TWO_PLACES, rounding=ROUND_HALF_UP))


QuantizedDecimal = Annotated[
    Decimal,
    PlainSerializer(
        _serialize_decimal_two_places,
        return_type=str,
        when_used="json",
    ),
]

CategoryKind = Literal["income", "expense", "debt_payment", "saving", "both"]
TransactionSource = Literal["manual", "ai_extraction", "csv_import"]
GoalStatus = Literal["active", "completed", "paused"]


class CategoryRecord(BaseModel):
    """Sistem veya kullanıcıya özel finans kategorisi."""

    model_config = ConfigDict(extra="ignore")

    id: UUID
    slug: str
    name: str
    kind: CategoryKind
    is_system: bool
    is_essential: bool
    color_token: str | None = None


class TransactionCreate(BaseModel):
    """Yeni finansal işlem oluşturma isteği (tutar tam sayı minor unit)."""

    model_config = ConfigDict(extra="forbid")

    category_slug: str | None = Field(default=None, min_length=1, max_length=80)
    category_id: UUID | None = None
    type: TransactionType
    description: str = Field(min_length=1, max_length=240)
    amount_minor: StrictInt = Field(ge=0)
    currency: CurrencyCode = "TRY"
    occurred_at: date
    is_approximate: bool = False
    source: TransactionSource = "manual"
    external_hash: str | None = Field(default=None, max_length=128)

    @field_validator("description")
    @classmethod
    def _strip_description(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("İşlem açıklaması boş olamaz.")
        return cleaned


class TransactionUpdate(BaseModel):
    """Mevcut finansal işlem güncelleme isteği."""

    model_config = ConfigDict(extra="forbid")

    category_slug: str | None = Field(default=None, min_length=1, max_length=80)
    category_id: UUID | None = None
    type: TransactionType | None = None
    description: str | None = Field(default=None, min_length=1, max_length=240)
    amount_minor: StrictInt | None = Field(default=None, ge=0)
    currency: CurrencyCode | None = None
    occurred_at: date | None = None
    is_approximate: bool | None = None

    @field_validator("description")
    @classmethod
    def _strip_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("İşlem açıklaması boş olamaz.")
        return cleaned


class TransactionRecord(BaseModel):
    """Kullanıcıya ait finansal işlem yanıt kaydı."""

    model_config = ConfigDict(extra="ignore")

    id: UUID
    category_slug: str | None = None
    category_id: UUID | None = None
    type: TransactionType
    description: str
    amount_minor: int
    currency: CurrencyCode
    occurred_at: str
    is_approximate: bool = False
    source: TransactionSource = "manual"
    created_at: str


class BudgetCreate(BaseModel):
    """Dönem bazlı kategori veya genel (`category_slug=None`) bütçe limiti oluşturma."""

    model_config = ConfigDict(extra="forbid")

    category_slug: str | None = Field(default=None, min_length=1, max_length=80)
    category_id: UUID | None = None
    period_year: StrictInt = Field(ge=2000, le=2100)
    period_month: StrictInt = Field(ge=1, le=12)
    limit_minor: StrictInt = Field(ge=0)
    currency: CurrencyCode = "TRY"


class BudgetUpdate(BaseModel):
    """Mevcut bütçe limiti güncelleme isteği."""

    model_config = ConfigDict(extra="forbid")

    limit_minor: StrictInt | None = Field(default=None, ge=0)
    period_year: StrictInt | None = Field(default=None, ge=2000, le=2100)
    period_month: StrictInt | None = Field(default=None, ge=1, le=12)
    currency: CurrencyCode | None = None


class BudgetRecord(BaseModel):
    """Kullanıcıya ait aylık bütçe limiti yanıt kaydı."""

    model_config = ConfigDict(extra="ignore")

    id: UUID
    category_slug: str | None = None
    category_id: UUID | None = None
    period_year: int
    period_month: int
    limit_minor: int
    currency: CurrencyCode


class SavingsGoalCreate(BaseModel):
    """Yeni tasarruf hedefi oluşturma isteği."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=160)
    target_minor: StrictInt = Field(gt=0)
    current_minor: StrictInt = Field(default=0, ge=0)
    currency: CurrencyCode = "TRY"
    target_date: date | None = None
    status: GoalStatus = "active"

    @field_validator("title")
    @classmethod
    def _strip_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Hedef başlığı boş olamaz.")
        return cleaned


class SavingsGoalUpdate(BaseModel):
    """Mevcut tasarruf hedefi güncelleme isteği."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=160)
    target_minor: StrictInt | None = Field(default=None, gt=0)
    current_minor: StrictInt | None = Field(default=None, ge=0)
    currency: CurrencyCode | None = None
    target_date: date | None = None
    status: GoalStatus | None = None

    @field_validator("title")
    @classmethod
    def _strip_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Hedef başlığı boş olamaz.")
        return cleaned


class SavingsGoalRecord(BaseModel):
    """Kullanıcıya ait tasarruf hedefi yanıt kaydı."""

    model_config = ConfigDict(extra="ignore")

    id: UUID
    title: str
    target_minor: int
    current_minor: int
    currency: CurrencyCode
    target_date: str | None = None
    status: GoalStatus = "active"


class CategoryTotalDTO(BaseModel):
    """Kategori gider toplamı DTO'su."""

    category_slug: str
    total_minor: int
    share_percent: QuantizedDecimal
    transaction_count: int


class BudgetVarianceDTO(BaseModel):
    """Bütçe sapma DTO'su."""

    category_slug: str | None
    limit_minor: int
    actual_minor: int
    variance_minor: int
    utilization_percent: QuantizedDecimal
    is_over_budget: bool


class SavingsGoalProgressDTO(BaseModel):
    """Tasarruf hedefi ilerleme DTO'su."""

    title: str
    target_minor: int
    current_minor: int
    remaining_minor: int
    progress_percent: QuantizedDecimal
    months_remaining: int | None
    required_monthly_minor: int | None


class RiskSignalDTO(BaseModel):
    """Deterministik risk sinyali DTO'su."""

    code: str
    severity: RiskSeverity
    evidence_metric: str
    message_tr: str


class DashboardSummaryDTO(BaseModel):
    """Dashboard dönem özeti yanıt modeli."""

    currency: CurrencyCode
    period_year: int
    period_month: int
    total_income_minor: int
    total_expense_minor: int
    total_debt_payment_minor: int
    total_saving_minor: int
    net_cashflow_minor: int
    savings_rate_percent: QuantizedDecimal | None
    debt_to_income_percent: QuantizedDecimal | None
    category_totals: list[CategoryTotalDTO]
    budget_variances: list[BudgetVarianceDTO]
    goal_progress: list[SavingsGoalProgressDTO]
    risk_signals: list[RiskSignalDTO]
    recent_transactions: list[TransactionRecord]
