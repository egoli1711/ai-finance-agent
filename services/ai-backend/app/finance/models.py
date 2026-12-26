"""Deterministik Finance Engine için Pydantic v2 veri modelleri.

Tüm parasal tutarlar tam sayı minor unit (`*_minor`, örn. TRY için kuruş) olarak
taşınır; oran ve yüzdeler Python `Decimal` ile 2 ondalık basamağa (`ROUND_HALF_UP`)
yuvarlanır ve JSON serileştirmesinde hassasiyet kaybını önlemek için string üretir.
"""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, StrictInt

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


class FinanceTransactionInput(BaseModel):
    """Deterministik hesaplama motoruna verilen tekil işlem girdisi."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(min_length=1)
    type: TransactionType
    amount_minor: StrictInt = Field(ge=0)
    currency: CurrencyCode = "TRY"
    category_slug: str = Field(min_length=1)
    description: str = Field(min_length=1)
    occurred_at: date
    is_approximate: bool = False


class BudgetInput(BaseModel):
    """Kategori bazlı veya genel (`category_slug=None`) aylık bütçe girdisi."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    category_slug: str | None = None
    limit_minor: StrictInt = Field(ge=0)
    currency: CurrencyCode = "TRY"


class SavingsGoalInput(BaseModel):
    """Tasarruf hedefi ilerleme ve aylık birikim hesabı girdisi."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    title: str = Field(min_length=1)
    target_minor: StrictInt = Field(gt=0)
    current_minor: StrictInt = Field(default=0, ge=0)
    currency: CurrencyCode = "TRY"
    target_date: date | None = None


class CategoryTotal(BaseModel):
    """Kategori bazlı gider toplamı ve toplam gider içindeki payı."""

    model_config = ConfigDict(frozen=True)

    category_slug: str
    total_minor: int
    share_percent: QuantizedDecimal
    transaction_count: int


class BudgetVariance(BaseModel):
    """Bütçe limiti ile gerçekleşen harcama arasındaki sapma özeti."""

    model_config = ConfigDict(frozen=True)

    category_slug: str | None
    limit_minor: int
    actual_minor: int
    variance_minor: int
    utilization_percent: QuantizedDecimal
    is_over_budget: bool


class SavingsGoalProgress(BaseModel):
    """Tasarruf hedefi tamamlanma oranı ve kalan aylık gereksinim."""

    model_config = ConfigDict(frozen=True)

    title: str
    target_minor: int
    current_minor: int
    remaining_minor: int
    progress_percent: QuantizedDecimal
    months_remaining: int | None
    required_monthly_minor: int | None


class PeriodComparison(BaseModel):
    """Önceki dönemle deterministik gelir ve gider karşılaştırması."""

    model_config = ConfigDict(frozen=True)

    previous_income_minor: int
    previous_expense_minor: int
    income_delta_minor: int
    expense_delta_minor: int
    income_change_percent: QuantizedDecimal | None
    expense_change_percent: QuantizedDecimal | None


class DeterministicRiskSignal(BaseModel):
    """Kural tabanlı, yeniden üretilebilir finansal dikkat/risk sinyali."""

    model_config = ConfigDict(frozen=True)

    code: str
    severity: RiskSeverity
    evidence_metric: str
    message_tr: str


class FinanceMetrics(BaseModel):
    """Ham işlemlerden üretilmiş eksiksiz deterministik finansal özet."""

    model_config = ConfigDict(frozen=True)

    currency: CurrencyCode
    total_income_minor: int
    total_expense_minor: int
    total_debt_payment_minor: int
    total_saving_minor: int
    net_cashflow_minor: int
    savings_rate_percent: QuantizedDecimal | None
    debt_to_income_percent: QuantizedDecimal | None
    category_totals: list[CategoryTotal]
    budget_variances: list[BudgetVariance]
    goal_progress: list[SavingsGoalProgress]
    period_comparison: PeriodComparison | None
    duplicate_candidate_ids: list[tuple[str, str]]
    risk_signals: list[DeterministicRiskSignal]
