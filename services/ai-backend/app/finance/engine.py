"""Deterministik finansal hesaplama motoru.

Bu modülde hiçbir parasal hesaplamada ikili kayan noktalı sayı kullanılmaz.
Tüm tutarlar `int` minor unit (`*_minor`), tüm oran/yüzde hesaplamaları ise
`ROUND_HALF_UP` ile 2 ondalık basamağa yuvarlanan Python `Decimal` ile yapılır.
"""

import re
from collections import defaultdict
from collections.abc import Sequence
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from app.finance.models import (
    BudgetInput,
    BudgetVariance,
    CategoryTotal,
    DeterministicRiskSignal,
    FinanceMetrics,
    FinanceTransactionInput,
    PeriodComparison,
    RiskSeverity,
    SavingsGoalInput,
    SavingsGoalProgress,
)
from app.schemas.common import CurrencyCode

_ZERO = Decimal("0.00")
_HUNDRED = Decimal("100")
_TWO_PLACES = Decimal("0.01")

_HIGH_DEBT_RATIO = Decimal("40.00")
_MEDIUM_DEBT_RATIO = Decimal("25.00")
_HIGH_BUDGET_UTILIZATION = Decimal("120.00")
_CATEGORY_CONCENTRATION_LIMIT = Decimal("45.00")

_CURRENCY_PREFIX_SUFFIX_RE = re.compile(r"^(?:₺|try|tl)\s*|\s*(?:₺|try|tl)$", re.IGNORECASE)
_TR_BOTH_SEPARATORS_RE = re.compile(r"^\d{1,3}(?:\.\d{3})+,\d{1,2}$", re.ASCII)
_INTL_BOTH_SEPARATORS_RE = re.compile(r"^\d{1,3}(?:,\d{3})+\.\d{1,2}$", re.ASCII)
_TR_THOUSANDS_DOT_ONLY_RE = re.compile(r"^\d{1,3}(?:\.\d{3})+$", re.ASCII)
_DECIMAL_DOT_ONLY_RE = re.compile(r"^\d+\.\d{1,2}$", re.ASCII)
_DECIMAL_COMMA_ONLY_RE = re.compile(r"^\d+(?:,\d{1,2})?$", re.ASCII)


def _quantize_percent(numerator: int, denominator: int) -> Decimal | None:
    if denominator == 0:
        return None
    raw = (Decimal(numerator) * _HUNDRED) / Decimal(denominator)
    return raw.quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)


def _normalize_description(description: str) -> str:
    return " ".join(description.strip().casefold().split())


def _validate_currencies(
    expected: CurrencyCode,
    items: Sequence[FinanceTransactionInput | BudgetInput | SavingsGoalInput],
    label: str,
) -> None:
    for item in items:
        if item.currency != expected:
            raise ValueError(
                f"Karışık para birimi desteklenmiyor ({label}): "
                f"beklenen {expected}, bulunan {item.currency}."
            )


def _ceil_div_nonnegative(numerator: int, denominator: int) -> int:
    if numerator <= 0:
        return 0
    return (numerator + denominator - 1) // denominator


def _months_until(reference_date: date, target_date: date) -> int:
    if target_date <= reference_date:
        return 0
    raw_months = (target_date.year - reference_date.year) * 12 + (
        target_date.month - reference_date.month
    )
    return max(1, raw_months)


def parse_tr_amount_to_minor(raw: str) -> int:
    """Türkçe ve standart ondalık tutar dizgelerini minor unit `int` değerine çevirir.

    Örnekler:
      - `"52.000"` -> `5200000`
      - `"1.250,50"` -> `125050`
      - `"1250.50"` -> `125050`
      - `"500"` -> `50000`
      - `"1.250,50 TL"` -> `125050`

    Negatif, boş, belirsiz veya sayısal olmayan girdilerde `ValueError` fırlatır.
    """
    if not isinstance(raw, str):
        raise ValueError("Tutar metin (str) formatında olmalıdır.")

    cleaned = raw.strip()
    if not cleaned:
        raise ValueError("Tutar boş olamaz.")

    cleaned = _CURRENCY_PREFIX_SUFFIX_RE.sub("", cleaned).strip()
    if not cleaned:
        raise ValueError("Tutar sayısal değer içermelidir.")

    if cleaned[0] in {"-", "+"}:
        raise ValueError("Negatif veya işaretli tutar kabul edilmez.")

    normalized: str
    if "," in cleaned and "." in cleaned:
        if _TR_BOTH_SEPARATORS_RE.fullmatch(cleaned):
            normalized = cleaned.replace(".", "").replace(",", ".")
        elif _INTL_BOTH_SEPARATORS_RE.fullmatch(cleaned):
            normalized = cleaned.replace(",", "")
        else:
            raise ValueError("Geçersiz binlik/ondalık ayırıcı biçimi.")
    elif "." in cleaned:
        if _TR_THOUSANDS_DOT_ONLY_RE.fullmatch(cleaned):
            normalized = cleaned.replace(".", "")
        elif _DECIMAL_DOT_ONLY_RE.fullmatch(cleaned):
            normalized = cleaned
        else:
            raise ValueError("Geçersiz nokta ayırıcı biçimi.")
    elif "," in cleaned:
        if _DECIMAL_COMMA_ONLY_RE.fullmatch(cleaned):
            normalized = cleaned.replace(",", ".")
        else:
            raise ValueError("Geçersiz virgül ayırıcı biçimi.")
    elif cleaned.isascii() and cleaned.isdigit():
        normalized = cleaned
    else:
        raise ValueError("Tutar geçerli bir sayısal ifade değildir.")

    try:
        major_amount = Decimal(normalized)
    except InvalidOperation as exc:
        raise ValueError("Tutar ondalık sayıya dönüştürülemedi.") from exc

    if not major_amount.is_finite() or major_amount < Decimal("0"):
        raise ValueError("Tutar sonlu ve negatif olmayan bir sayı olmalıdır.")

    minor_decimal = major_amount * _HUNDRED
    if minor_decimal != minor_decimal.to_integral_value():
        raise ValueError("Tutar en fazla 2 ondalık basamak (kuruş/sent) içerebilir.")

    return int(minor_decimal)


def _compute_category_totals(
    transactions: Sequence[FinanceTransactionInput],
    total_expense_minor: int,
) -> list[CategoryTotal]:
    totals: dict[str, int] = defaultdict(int)
    counts: dict[str, int] = defaultdict(int)

    for tx in transactions:
        if tx.type != "expense":
            continue
        totals[tx.category_slug] += tx.amount_minor
        counts[tx.category_slug] += 1

    ordered_slugs = sorted(totals.keys(), key=lambda slug: (-totals[slug], slug))
    result: list[CategoryTotal] = []
    for slug in ordered_slugs:
        total_minor = totals[slug]
        share = _quantize_percent(total_minor, total_expense_minor) or _ZERO
        result.append(
            CategoryTotal(
                category_slug=slug,
                total_minor=total_minor,
                share_percent=share,
                transaction_count=counts[slug],
            )
        )
    return result


def _compute_budget_variances(
    transactions: Sequence[FinanceTransactionInput],
    budgets: Sequence[BudgetInput],
    total_outflow_minor: int,
) -> list[BudgetVariance]:
    outflow_by_category: dict[str, int] = defaultdict(int)
    for tx in transactions:
        if tx.type in {"expense", "debt_payment"}:
            outflow_by_category[tx.category_slug] += tx.amount_minor

    variances: list[BudgetVariance] = []
    for budget in budgets:
        actual_minor = (
            total_outflow_minor
            if budget.category_slug is None
            else outflow_by_category.get(budget.category_slug, 0)
        )
        variance_minor = budget.limit_minor - actual_minor
        is_over_budget = actual_minor > budget.limit_minor
        if budget.limit_minor == 0:
            utilization_percent = _ZERO if actual_minor == 0 else _HUNDRED
        else:
            utilization_percent = _quantize_percent(actual_minor, budget.limit_minor) or _ZERO

        variances.append(
            BudgetVariance(
                category_slug=budget.category_slug,
                limit_minor=budget.limit_minor,
                actual_minor=actual_minor,
                variance_minor=variance_minor,
                utilization_percent=utilization_percent,
                is_over_budget=is_over_budget,
            )
        )
    return variances


def _compute_goal_progress(
    goals: Sequence[SavingsGoalInput],
    reference_date: date,
) -> list[SavingsGoalProgress]:
    progress_list: list[SavingsGoalProgress] = []
    for goal in goals:
        remaining_minor = max(0, goal.target_minor - goal.current_minor)
        progress_percent = _quantize_percent(goal.current_minor, goal.target_minor) or _ZERO

        months_remaining: int | None
        required_monthly_minor: int | None
        if goal.target_date is None:
            months_remaining = None
            required_monthly_minor = None
        else:
            months_remaining = _months_until(reference_date, goal.target_date)
            if remaining_minor == 0:
                required_monthly_minor = 0
            elif months_remaining == 0:
                required_monthly_minor = remaining_minor
            else:
                required_monthly_minor = _ceil_div_nonnegative(remaining_minor, months_remaining)

        progress_list.append(
            SavingsGoalProgress(
                title=goal.title,
                target_minor=goal.target_minor,
                current_minor=goal.current_minor,
                remaining_minor=remaining_minor,
                progress_percent=progress_percent,
                months_remaining=months_remaining,
                required_monthly_minor=required_monthly_minor,
            )
        )
    return progress_list


def _detect_duplicate_candidates(
    transactions: Sequence[FinanceTransactionInput],
) -> list[tuple[str, str]]:
    ordered = sorted(transactions, key=lambda tx: (tx.occurred_at, tx.id))
    normalized_descs = [_normalize_description(tx.description) for tx in ordered]
    candidates: list[tuple[str, str]] = []

    for i in range(len(ordered)):
        left = ordered[i]
        left_desc = normalized_descs[i]
        for j in range(i + 1, len(ordered)):
            right = ordered[j]
            if left.type != right.type or left.amount_minor != right.amount_minor:
                continue
            if left_desc == normalized_descs[j] or left.occurred_at == right.occurred_at:
                candidates.append((left.id, right.id))
    return candidates


def _compute_period_comparison(
    total_income_minor: int,
    total_expense_minor: int,
    previous_transactions: Sequence[FinanceTransactionInput] | None,
) -> PeriodComparison | None:
    if previous_transactions is None:
        return None

    previous_income_minor = sum(
        tx.amount_minor for tx in previous_transactions if tx.type == "income"
    )
    previous_expense_minor = sum(
        tx.amount_minor for tx in previous_transactions if tx.type == "expense"
    )
    income_delta_minor = total_income_minor - previous_income_minor
    expense_delta_minor = total_expense_minor - previous_expense_minor

    return PeriodComparison(
        previous_income_minor=previous_income_minor,
        previous_expense_minor=previous_expense_minor,
        income_delta_minor=income_delta_minor,
        expense_delta_minor=expense_delta_minor,
        income_change_percent=_quantize_percent(income_delta_minor, previous_income_minor),
        expense_change_percent=_quantize_percent(expense_delta_minor, previous_expense_minor),
    )


def _evaluate_risk_signals(
    *,
    total_income_minor: int,
    total_expense_minor: int,
    total_debt_payment_minor: int,
    debt_to_income_percent: Decimal | None,
    category_totals: Sequence[CategoryTotal],
    budget_variances: Sequence[BudgetVariance],
    duplicate_candidate_ids: Sequence[tuple[str, str]],
) -> list[DeterministicRiskSignal]:
    signals: list[DeterministicRiskSignal] = []

    if total_income_minor == 0:
        signals.append(
            DeterministicRiskSignal(
                code="MISSING_INCOME",
                severity="info",
                evidence_metric="total_income_minor",
                message_tr=(
                    "Seçili dönemde gelir kaydı bulunmuyor; tasarruf ve borç oranları "
                    "hesaplanamadı."
                ),
            )
        )

    total_outflow_minor = total_expense_minor + total_debt_payment_minor
    if total_outflow_minor > total_income_minor:
        signals.append(
            DeterministicRiskSignal(
                code="CASHFLOW_DEFICIT",
                severity="high",
                evidence_metric="net_cashflow_minor",
                message_tr="Toplam gider ve borç ödemeleri, toplam gelirin üzerinde.",
            )
        )

    if debt_to_income_percent is not None:
        if debt_to_income_percent >= _HIGH_DEBT_RATIO:
            signals.append(
                DeterministicRiskSignal(
                    code="HIGH_DEBT_BURDEN",
                    severity="high",
                    evidence_metric="debt_to_income_percent",
                    message_tr=f"Borç ödeme yükü gelirin %{debt_to_income_percent} seviyesinde.",
                )
            )
        elif debt_to_income_percent >= _MEDIUM_DEBT_RATIO:
            signals.append(
                DeterministicRiskSignal(
                    code="ELEVATED_DEBT_BURDEN",
                    severity="medium",
                    evidence_metric="debt_to_income_percent",
                    message_tr=f"Borç ödeme yükü gelirin %{debt_to_income_percent} seviyesinde.",
                )
            )

    for bv in budget_variances:
        if not bv.is_over_budget:
            continue
        severity: RiskSeverity = (
            "high"
            if bv.limit_minor == 0 or bv.utilization_percent >= _HIGH_BUDGET_UTILIZATION
            else "medium"
        )
        scope_label = bv.category_slug if bv.category_slug is not None else "overall"
        display_scope = bv.category_slug if bv.category_slug is not None else "genel"
        signals.append(
            DeterministicRiskSignal(
                code="BUDGET_OVERRUN",
                severity=severity,
                evidence_metric=f"budget_variance:{scope_label}",
                message_tr=(
                    f"'{display_scope}' bütçesi %{bv.utilization_percent} kullanım ile aşıldı."
                ),
            )
        )

    if total_expense_minor > 0:
        for ct in category_totals:
            if ct.share_percent >= _CATEGORY_CONCENTRATION_LIMIT:
                signals.append(
                    DeterministicRiskSignal(
                        code="CATEGORY_CONCENTRATION",
                        severity="low",
                        evidence_metric=f"category_share:{ct.category_slug}",
                        message_tr=(
                            f"'{ct.category_slug}' kategorisi toplam giderlerin "
                            f"%{ct.share_percent} payını oluşturuyor."
                        ),
                    )
                )

    if duplicate_candidate_ids:
        signals.append(
            DeterministicRiskSignal(
                code="DUPLICATE_CANDIDATES",
                severity="info",
                evidence_metric="duplicate_candidate_count",
                message_tr=(
                    f"{len(duplicate_candidate_ids)} adet olası mükerrer işlem çifti tespit edildi."
                ),
            )
        )

    return signals


def calculate_finance_metrics(
    transactions: Sequence[FinanceTransactionInput],
    *,
    currency: CurrencyCode = "TRY",
    budgets: Sequence[BudgetInput] | None = None,
    goals: Sequence[SavingsGoalInput] | None = None,
    previous_transactions: Sequence[FinanceTransactionInput] | None = None,
    reference_date: date | None = None,
) -> FinanceMetrics:
    """Ham işlem listesinden eksiksiz deterministik finans metriklerini hesaplar.

    Kurallar:
      - Farklı para birimleri sessizce toplanmaz; uyuşmazlıkta `ValueError` fırlatılır.
      - `net_cashflow_minor = total_income_minor - total_expense_minor - total_debt_payment_minor`.
        `saving` kayıtları tüketim gideri sayılmaz ve ayrıca `total_saving_minor` içinde raporlanır.
      - `savings_rate_percent` ve `debt_to_income_percent`, `total_income_minor == 0` ise `None`
        döner (sıfıra bölünme güvenlidir).
      - `category_totals`, `type == "expense"` işlemlerini özetler.
      - `budget_variances`, genel bütçede (`category_slug=None`) `expense + debt_payment`,
        kategori bütçesinde ise ilgili kategorideki `expense + debt_payment` toplamını kullanır.
      - `required_monthly_minor`, hedefe ulaşmayı garanti etmek için yukarı yuvarlanan (ceiling)
        tam sayı bölme kullanır.
    """
    budget_list = budgets if budgets is not None else ()
    goal_list = goals if goals is not None else ()

    _validate_currencies(currency, transactions, "transactions")
    _validate_currencies(currency, budget_list, "budgets")
    _validate_currencies(currency, goal_list, "goals")
    if previous_transactions is not None:
        _validate_currencies(currency, previous_transactions, "previous_transactions")

    total_income_minor = sum(tx.amount_minor for tx in transactions if tx.type == "income")
    total_expense_minor = sum(tx.amount_minor for tx in transactions if tx.type == "expense")
    total_debt_payment_minor = sum(
        tx.amount_minor for tx in transactions if tx.type == "debt_payment"
    )
    total_saving_minor = sum(tx.amount_minor for tx in transactions if tx.type == "saving")

    total_outflow_minor = total_expense_minor + total_debt_payment_minor
    net_cashflow_minor = total_income_minor - total_outflow_minor

    savings_rate_percent = _quantize_percent(net_cashflow_minor, total_income_minor)
    debt_to_income_percent = _quantize_percent(total_debt_payment_minor, total_income_minor)

    category_totals = _compute_category_totals(transactions, total_expense_minor)
    budget_variances = _compute_budget_variances(transactions, budget_list, total_outflow_minor)
    goal_progress = _compute_goal_progress(goal_list, reference_date or date.today())
    period_comparison = _compute_period_comparison(
        total_income_minor,
        total_expense_minor,
        previous_transactions,
    )
    duplicate_candidate_ids = _detect_duplicate_candidates(transactions)
    risk_signals = _evaluate_risk_signals(
        total_income_minor=total_income_minor,
        total_expense_minor=total_expense_minor,
        total_debt_payment_minor=total_debt_payment_minor,
        debt_to_income_percent=debt_to_income_percent,
        category_totals=category_totals,
        budget_variances=budget_variances,
        duplicate_candidate_ids=duplicate_candidate_ids,
    )

    return FinanceMetrics(
        currency=currency,
        total_income_minor=total_income_minor,
        total_expense_minor=total_expense_minor,
        total_debt_payment_minor=total_debt_payment_minor,
        total_saving_minor=total_saving_minor,
        net_cashflow_minor=net_cashflow_minor,
        savings_rate_percent=savings_rate_percent,
        debt_to_income_percent=debt_to_income_percent,
        category_totals=category_totals,
        budget_variances=budget_variances,
        goal_progress=goal_progress,
        period_comparison=period_comparison,
        duplicate_candidate_ids=duplicate_candidate_ids,
        risk_signals=risk_signals,
    )
