"""Deterministik Finance Engine (Decimal / minor-unit int) birim testleri."""

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from app.finance.engine import calculate_finance_metrics, parse_tr_amount_to_minor
from app.finance.models import (
    BudgetInput,
    FinanceTransactionInput,
    SavingsGoalInput,
    TransactionType,
)
from app.schemas.common import CurrencyCode


def _tx(
    tx_id: str,
    tx_type: TransactionType,
    amount_minor: int,
    *,
    category_slug: str = "diger",
    description: str = "Sentetik İşlem",
    occurred_at: date = date(2026, 3, 15),
    currency: CurrencyCode = "TRY",
) -> FinanceTransactionInput:
    return FinanceTransactionInput(
        id=tx_id,
        type=tx_type,
        amount_minor=amount_minor,
        currency=currency,
        category_slug=category_slug,
        description=description,
        occurred_at=occurred_at,
    )


def test_52000_tl_scenario_exact_minor_and_decimal_math() -> None:
    """52.000 TL gelir senaryosunda kuruş ve Decimal oranları tam eşleşmelidir."""
    transactions = [
        _tx("tx-1", "income", 5_200_000, category_slug="gelir-maas", description="Aylık Maaş"),
        _tx("tx-2", "expense", 1_800_000, category_slug="konut-kira", description="Ev Kirası"),
        _tx("tx-3", "expense", 650_000, category_slug="market-gida", description="Market"),
        _tx("tx-4", "expense", 245_000, category_slug="faturalar", description="Faturalar"),
        _tx(
            "tx-5",
            "debt_payment",
            500_000,
            category_slug="borc-kredi-odemesi",
            description="Kredi Taksiti",
        ),
    ]
    goals = [
        SavingsGoalInput(
            title="Acil Durum Fonu",
            target_minor=2_000_000,
            current_minor=0,
            currency="TRY",
            target_date=date(2026, 6, 15),
        )
    ]

    metrics = calculate_finance_metrics(
        transactions,
        currency="TRY",
        goals=goals,
        reference_date=date(2026, 3, 15),
    )

    assert metrics.total_income_minor == 5_200_000
    assert metrics.total_expense_minor == 2_695_000
    assert metrics.total_debt_payment_minor == 500_000
    assert metrics.total_saving_minor == 0
    assert metrics.net_cashflow_minor == 2_005_000
    assert metrics.savings_rate_percent == Decimal("38.56")
    assert metrics.debt_to_income_percent == Decimal("9.62")
    assert metrics.period_comparison is None

    assert len(metrics.goal_progress) == 1
    goal = metrics.goal_progress[0]
    assert goal.remaining_minor == 2_000_000
    assert goal.months_remaining == 3
    assert goal.required_monthly_minor == 666_667
    assert goal.progress_percent == Decimal("0.00")

    dumped = metrics.model_dump(mode="json")
    assert dumped["savings_rate_percent"] == "38.56"
    assert dumped["debt_to_income_percent"] == "9.62"


def test_saving_transactions_do_not_reduce_net_cashflow_as_consumption() -> None:
    """`saving` işlemleri tüketim gideri sayılmaz ve `total_saving_minor` içinde izlenir."""
    transactions = [
        _tx("tx-inc", "income", 1_000_000, category_slug="gelir-maas"),
        _tx("tx-exp", "expense", 400_000, category_slug="market-gida"),
        _tx("tx-sav", "saving", 250_000, category_slug="tasarruf"),
    ]
    metrics = calculate_finance_metrics(transactions, currency="TRY")

    assert metrics.total_expense_minor == 400_000
    assert metrics.total_saving_minor == 250_000
    assert metrics.net_cashflow_minor == 600_000
    assert metrics.savings_rate_percent == Decimal("60.00")


def test_mixed_currency_raises_value_error_across_all_collections() -> None:
    """Karışık para birimleri sessizce toplanmamalı, ValueError fırlatmalıdır."""
    with pytest.raises(ValueError, match="Karışık para birimi"):
        calculate_finance_metrics(
            [_tx("tx-1", "expense", 100_000, currency="USD")],
            currency="TRY",
        )

    with pytest.raises(ValueError, match="Karışık para birimi"):
        calculate_finance_metrics(
            [_tx("tx-1", "expense", 100_000, currency="TRY")],
            currency="TRY",
            budgets=[BudgetInput(category_slug="market-gida", limit_minor=500_000, currency="EUR")],
        )

    with pytest.raises(ValueError, match="Karışık para birimi"):
        calculate_finance_metrics(
            [_tx("tx-1", "expense", 100_000, currency="TRY")],
            currency="TRY",
            goals=[SavingsGoalInput(title="Tatil", target_minor=1_000_000, currency="GBP")],
        )

    with pytest.raises(ValueError, match="Karışık para birimi"):
        calculate_finance_metrics(
            [_tx("tx-1", "expense", 100_000, currency="TRY")],
            currency="TRY",
            previous_transactions=[_tx("prev-1", "expense", 50_000, currency="USD")],
        )


def test_zero_income_division_safety_and_missing_income_signal() -> None:
    """Gelir sıfır olduğunda oranlar None olmalı ve MISSING_INCOME sinyali üretilmelidir."""
    metrics = calculate_finance_metrics(
        [
            _tx("tx-1", "expense", 150_000, category_slug="market-gida"),
            _tx("tx-2", "debt_payment", 50_000, category_slug="borc-kredi-odemesi"),
        ],
        currency="TRY",
    )

    assert metrics.total_income_minor == 0
    assert metrics.net_cashflow_minor == -200_000
    assert metrics.savings_rate_percent is None
    assert metrics.debt_to_income_percent is None
    codes = {sig.code for sig in metrics.risk_signals}
    assert "MISSING_INCOME" in codes
    assert "CASHFLOW_DEFICIT" in codes


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("52.000", 5_200_000),
        ("1.250,50", 125_050),
        ("1250.50", 125_050),
        ("500", 50_000),
        ("0", 0),
        ("0,00", 0),
        ("1.250,50 TL", 125_050),
        ("₺52.000", 5_200_000),
        ("TRY 999,5", 99_950),
    ],
)
def test_parse_tr_amount_to_minor_valid(raw: str, expected: int) -> None:
    """Türkçe ve standart ondalık tutar dizgeleri hatasız kuruş int üretmelidir."""
    assert parse_tr_amount_to_minor(raw) == expected


@pytest.mark.parametrize(
    "invalid_raw",
    [
        "",
        "   ",
        "TL",
        "-500",
        "+500",
        "-1.250,50",
        "NaN",
        "Infinity",
        "1e5",
        "1E+4",
        "12,345",
        "12.3456",
        "1.23.456",
        "abc",
        "12,50,00",
    ],
)
def test_parse_tr_amount_to_minor_rejects_invalid(invalid_raw: str) -> None:
    """Negatif, NaN, bilimsel gösterim ve >2 ondalıklı değerler reddedilmelidir."""
    with pytest.raises(ValueError):
        parse_tr_amount_to_minor(invalid_raw)


def test_parse_tr_amount_to_minor_rejects_non_string() -> None:
    """String olmayan tutar girdisi reddedilmelidir."""
    non_str: Any = 500.0
    with pytest.raises(ValueError):
        parse_tr_amount_to_minor(non_str)


@pytest.mark.parametrize("bad_amount", [100.0, 12.5, True, False, "100"])
def test_strict_int_rejects_float_bool_and_str(bad_amount: Any) -> None:
    """StrictInt alanları float, bool ve str değerlerini reddetmelidir."""
    with pytest.raises(ValidationError):
        FinanceTransactionInput(
            id="tx-bad",
            type="expense",
            amount_minor=bad_amount,
            currency="TRY",
            category_slug="market-gida",
            description="Test",
            occurred_at=date(2026, 3, 1),
        )

    with pytest.raises(ValidationError):
        BudgetInput(category_slug="market-gida", limit_minor=bad_amount, currency="TRY")

    with pytest.raises(ValidationError):
        SavingsGoalInput(title="Hedef", target_minor=bad_amount, currency="TRY")


def test_period_comparison_exact_deltas_and_zero_previous_base() -> None:
    """Önceki dönem verildiğinde fark ve yüzde değişimi tam hesaplanmalıdır."""
    current = [
        _tx("c-inc", "income", 6_000_000, category_slug="gelir-maas"),
        _tx("c-exp", "expense", 3_000_000, category_slug="market-gida"),
    ]
    previous = [
        _tx(
            "p-inc",
            "income",
            5_000_000,
            category_slug="gelir-maas",
            occurred_at=date(2026, 2, 1),
        ),
        _tx(
            "p-exp",
            "expense",
            4_000_000,
            category_slug="market-gida",
            occurred_at=date(2026, 2, 2),
        ),
    ]

    metrics = calculate_finance_metrics(current, currency="TRY", previous_transactions=previous)
    assert metrics.period_comparison is not None
    assert metrics.period_comparison.previous_income_minor == 5_000_000
    assert metrics.period_comparison.previous_expense_minor == 4_000_000
    assert metrics.period_comparison.income_delta_minor == 1_000_000
    assert metrics.period_comparison.expense_delta_minor == -1_000_000
    assert metrics.period_comparison.income_change_percent == Decimal("20.00")
    assert metrics.period_comparison.expense_change_percent == Decimal("-25.00")

    zero_prev_metrics = calculate_finance_metrics(current, currency="TRY", previous_transactions=[])
    assert zero_prev_metrics.period_comparison is not None
    assert zero_prev_metrics.period_comparison.income_change_percent is None
    assert zero_prev_metrics.period_comparison.expense_change_percent is None


def test_budget_variances_normal_over_budget_and_zero_limit() -> None:
    """Bütçe sapması normal, bütçe aşımı ve limit_minor == 0 durumlarını doğru hesaplamalıdır."""
    transactions = [
        _tx("t-1", "income", 5_000_000, category_slug="gelir-maas"),
        _tx("t-2", "expense", 400_000, category_slug="market-gida"),
        _tx("t-3", "expense", 300_000, category_slug="eglence"),
        _tx("t-4", "debt_payment", 200_000, category_slug="borc-kredi-odemesi"),
    ]
    budgets = [
        BudgetInput(category_slug="market-gida", limit_minor=500_000, currency="TRY"),
        BudgetInput(category_slug="eglence", limit_minor=200_000, currency="TRY"),
        BudgetInput(category_slug="abonelikler", limit_minor=0, currency="TRY"),
        BudgetInput(category_slug=None, limit_minor=0, currency="TRY"),
    ]

    metrics = calculate_finance_metrics(transactions, currency="TRY", budgets=budgets)
    by_slug = {bv.category_slug: bv for bv in metrics.budget_variances}

    market = by_slug["market-gida"]
    assert market.actual_minor == 400_000
    assert market.variance_minor == 100_000
    assert market.utilization_percent == Decimal("80.00")
    assert market.is_over_budget is False

    eglence = by_slug["eglence"]
    assert eglence.actual_minor == 300_000
    assert eglence.variance_minor == -100_000
    assert eglence.utilization_percent == Decimal("150.00")
    assert eglence.is_over_budget is True

    zero_unused = by_slug["abonelikler"]
    assert zero_unused.actual_minor == 0
    assert zero_unused.utilization_percent == Decimal("0.00")
    assert zero_unused.is_over_budget is False

    zero_overall = by_slug[None]
    assert zero_overall.actual_minor == 900_000
    assert zero_overall.utilization_percent == Decimal("100")
    assert zero_overall.is_over_budget is True

    overrun_signals = [s for s in metrics.risk_signals if s.code == "BUDGET_OVERRUN"]
    assert len(overrun_signals) == 2
    assert all(s.severity == "high" for s in overrun_signals)


def test_duplicate_detection_and_deterministic_risk_signals() -> None:
    """Mükerrer işlem adayları, borç yükü ve kategori yoğunlaşma sinyalleri üretilmelidir."""
    transactions = [
        _tx("t-inc", "income", 1_000_000, category_slug="gelir-maas"),
        _tx(
            "t-exp1",
            "expense",
            250_000,
            category_slug="market-gida",
            description="  Örnek   Market ",
            occurred_at=date(2026, 3, 10),
        ),
        _tx(
            "t-exp2",
            "expense",
            250_000,
            category_slug="market-gida",
            description="örnek market",
            occurred_at=date(2026, 3, 12),
        ),
        _tx(
            "t-debt",
            "debt_payment",
            450_000,
            category_slug="borc-kredi-odemesi",
            description="Taksit",
            occurred_at=date(2026, 3, 14),
        ),
    ]

    metrics = calculate_finance_metrics(transactions, currency="TRY")
    assert metrics.duplicate_candidate_ids == [("t-exp1", "t-exp2")]

    signals_by_code = {s.code: s for s in metrics.risk_signals}
    assert "HIGH_DEBT_BURDEN" in signals_by_code
    assert signals_by_code["HIGH_DEBT_BURDEN"].severity == "high"
    assert "CATEGORY_CONCENTRATION" in signals_by_code
    assert signals_by_code["CATEGORY_CONCENTRATION"].severity == "low"
    assert "DUPLICATE_CANDIDATES" in signals_by_code
    assert signals_by_code["DUPLICATE_CANDIDATES"].severity == "info"
