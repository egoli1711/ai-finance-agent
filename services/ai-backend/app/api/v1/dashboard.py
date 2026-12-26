"""Deterministik Finance Engine destekli dashboard dönem özeti uç noktası."""

import calendar
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.v1._deps import CurrentUserDep, RepoDep
from app.finance.engine import calculate_finance_metrics
from app.finance.models import BudgetInput, FinanceTransactionInput, SavingsGoalInput
from app.schemas.common import CurrencyCode
from app.schemas.finance import (
    BudgetVarianceDTO,
    CategoryTotalDTO,
    DashboardSummaryDTO,
    RiskSignalDTO,
    SavingsGoalProgressDTO,
)

router = APIRouter()


@router.get("/summary", response_model=DashboardSummaryDTO, summary="Aylık finans özeti")
def get_dashboard_summary(
    current_user: CurrentUserDep,
    repo: RepoDep,
    year: Annotated[int | None, Query(ge=2000, le=2100)] = None,
    month: Annotated[int | None, Query(ge=1, le=12)] = None,
    currency: Annotated[CurrencyCode, Query()] = "TRY",
) -> DashboardSummaryDTO:
    """Seçili dönem için deterministik Finance Engine metriklerini hesaplayıp döndürür."""
    today = datetime.now(UTC).date()
    period_year = year if year is not None else today.year
    period_month = month if month is not None else today.month
    last_day = calendar.monthrange(period_year, period_month)[1]
    period_start = date(period_year, period_month, 1)
    period_end = date(period_year, period_month, last_day)

    with ThreadPoolExecutor(max_workers=3) as executor:
        tx_future = executor.submit(
            repo.list_transactions,
            current_user.user_id,
            currency=currency,
            date_from=period_start,
            date_to=period_end,
            limit=5000,
        )
        budgets_future = executor.submit(
            repo.list_budgets,
            current_user.user_id,
            period_year=period_year,
            period_month=period_month,
            currency=currency,
        )
        goals_future = executor.submit(
            repo.list_goals,
            current_user.user_id,
            currency=currency,
        )
        transactions = tx_future.result()
        budgets = budgets_future.result()
        goals = [g for g in goals_future.result() if g.status == "active"]

    tx_inputs = [
        FinanceTransactionInput(
            id=str(tx.id),
            type=tx.type,
            amount_minor=tx.amount_minor,
            currency=tx.currency,
            category_slug=tx.category_slug or "diger",
            description=tx.description,
            occurred_at=date.fromisoformat(tx.occurred_at[:10]),
            is_approximate=tx.is_approximate,
        )
        for tx in transactions
    ]
    budget_inputs = [
        BudgetInput(
            category_slug=b.category_slug,
            limit_minor=b.limit_minor,
            currency=b.currency,
        )
        for b in budgets
    ]
    goal_inputs = [
        SavingsGoalInput(
            title=g.title,
            target_minor=g.target_minor,
            current_minor=g.current_minor,
            currency=g.currency,
            target_date=date.fromisoformat(g.target_date[:10]) if g.target_date else None,
        )
        for g in goals
    ]

    metrics = calculate_finance_metrics(
        tx_inputs,
        currency=currency,
        budgets=budget_inputs,
        goals=goal_inputs,
        reference_date=period_end,
    )

    return DashboardSummaryDTO(
        currency=currency,
        period_year=period_year,
        period_month=period_month,
        total_income_minor=metrics.total_income_minor,
        total_expense_minor=metrics.total_expense_minor,
        total_debt_payment_minor=metrics.total_debt_payment_minor,
        total_saving_minor=metrics.total_saving_minor,
        net_cashflow_minor=metrics.net_cashflow_minor,
        savings_rate_percent=metrics.savings_rate_percent,
        debt_to_income_percent=metrics.debt_to_income_percent,
        category_totals=[
            CategoryTotalDTO(
                category_slug=ct.category_slug,
                total_minor=ct.total_minor,
                share_percent=ct.share_percent,
                transaction_count=ct.transaction_count,
            )
            for ct in metrics.category_totals
        ],
        budget_variances=[
            BudgetVarianceDTO(
                category_slug=bv.category_slug,
                limit_minor=bv.limit_minor,
                actual_minor=bv.actual_minor,
                variance_minor=bv.variance_minor,
                utilization_percent=bv.utilization_percent,
                is_over_budget=bv.is_over_budget,
            )
            for bv in metrics.budget_variances
        ],
        goal_progress=[
            SavingsGoalProgressDTO(
                title=gp.title,
                target_minor=gp.target_minor,
                current_minor=gp.current_minor,
                remaining_minor=gp.remaining_minor,
                progress_percent=gp.progress_percent,
                months_remaining=gp.months_remaining,
                required_monthly_minor=gp.required_monthly_minor,
            )
            for gp in metrics.goal_progress
        ],
        risk_signals=[
            RiskSignalDTO(
                code=sig.code,
                severity=sig.severity,
                evidence_metric=sig.evidence_metric,
                message_tr=sig.message_tr,
            )
            for sig in metrics.risk_signals
        ],
        recent_transactions=transactions[:10],
    )
