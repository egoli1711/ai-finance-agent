"""7 ajanlı LangGraph durum makinesi ve deterministik Finance Engine entegrasyonu."""

import calendar
from collections.abc import Sequence
from datetime import date
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.agents.analysis import run_analysis_agent
from app.agents.categorization import run_categorization_agent
from app.agents.critic import run_critic_agent
from app.agents.extraction import run_extraction_agent
from app.agents.report import run_report_agent
from app.agents.risk import run_risk_agent
from app.agents.savings import run_savings_agent
from app.agents.state import AnalysisState
from app.finance.engine import calculate_finance_metrics
from app.finance.models import BudgetInput, FinanceTransactionInput, SavingsGoalInput
from app.llm.base import LLMProvider, LLMProviderError
from app.llm.factory import get_llm_provider
from app.schemas.common import CurrencyCode

_DEFAULT_CHECKPOINTER = MemorySaver()


def _add_months(base_date: date, months: int) -> date:
    month_index = (base_date.month - 1) + months
    year = base_date.year + (month_index // 12)
    month = (month_index % 12) + 1
    last_day = calendar.monthrange(year, month)[1]
    day = min(base_date.day, last_day)
    return date(year, month, day)


def _run_finance_engine_node(state: AnalysisState) -> dict[str, Any]:
    """Deterministik Finance Engine düğümü (0 LLM çağrısı, yalnızca int/Decimal)."""
    if state.extraction is None or state.categorization is None:
        return {
            "current_step": "finance_engine",
            "status": "failed",
            "errors": [*state.errors, "finance_engine:MISSING_PREREQUISITES"],
        }

    ref_date = state.reference_date or state.period_end or state.period_start or date.today()
    cat_by_id = {item.temp_id: item for item in state.categorization.items}

    transactions: list[FinanceTransactionInput] = []
    currencies_seen: set[CurrencyCode] = set()
    missing_questions: list[str] = []

    for item in state.extraction.items:
        if item.amount_minor is None:
            missing_questions.append(
                f"'{item.description}' kalemi için tutar eksik olduğundan hesaplama yapılamadı."
            )
            continue
        if item.currency is None:
            missing_questions.append(
                f"'{item.description}' kalemi için para birimi eksik; hesaplama yapılamadı."
            )
            continue
        currencies_seen.add(item.currency)
        categorized = cat_by_id.get(item.temp_id)
        category_slug = categorized.category_slug if categorized is not None else "diger"
        occurred = item.occurred_at or ref_date
        transactions.append(
            FinanceTransactionInput(
                id=item.temp_id,
                type=item.type,
                amount_minor=item.amount_minor,
                currency=item.currency,
                category_slug=category_slug,
                description=item.description,
                occurred_at=occurred,
                is_approximate=item.is_approximate,
            )
        )

    if missing_questions:
        return {
            "current_step": "finance_engine",
            "status": "needs_input",
            "clarification_questions": [*state.clarification_questions, *missing_questions],
        }

    if len(currencies_seen) > 1:
        mixed_label = ", ".join(sorted(currencies_seen))
        return {
            "current_step": "finance_engine",
            "status": "needs_input",
            "clarification_questions": [
                *state.clarification_questions,
                (
                    f"Karışık para birimleri tespit edildi ({mixed_label}). "
                    "Lütfen tek para biriminde doğrulayın."
                ),
            ],
        }

    effective_currency: CurrencyCode = (
        next(iter(currencies_seen)) if len(currencies_seen) == 1 else state.currency
    )

    combined_goals: list[SavingsGoalInput] = list(state.goals)
    for extracted_goal in state.extraction.goals:
        if extracted_goal.target_minor is None or extracted_goal.target_minor <= 0:
            continue
        goal_currency = extracted_goal.currency or effective_currency
        target_date = extracted_goal.target_date
        if target_date is None and extracted_goal.horizon_months is not None:
            target_date = _add_months(ref_date, extracted_goal.horizon_months)
        combined_goals.append(
            SavingsGoalInput(
                title=extracted_goal.title,
                target_minor=extracted_goal.target_minor,
                current_minor=0,
                currency=goal_currency,
                target_date=target_date,
            )
        )

    try:
        metrics = calculate_finance_metrics(
            transactions,
            currency=effective_currency,
            budgets=state.budgets,
            goals=combined_goals,
            previous_transactions=state.previous_transactions,
            reference_date=ref_date,
        )
    except ValueError:
        return {
            "current_step": "finance_engine",
            "status": "needs_review",
            "errors": [*state.errors, "finance_engine:VALIDATION_ERROR"],
        }

    return {
        "currency": effective_currency,
        "goals": combined_goals,
        "finance_transactions": transactions,
        "metrics": metrics,
        "current_step": "finance_engine",
        "status": "running",
    }


def _should_continue_or_stop(state: AnalysisState) -> str:
    if state.status in ("failed", "needs_review", "needs_input", "cancelled"):
        return "stop"
    return "continue"


def _route_after_critic(state: AnalysisState) -> str:
    if state.status in ("failed", "needs_review", "needs_input", "cancelled"):
        return "stop"
    if state.critic is not None:
        if state.critic.status == "needs_user_clarification":
            return "stop"
        if state.critic.status == "needs_revision" and state.revision_count < 1:
            return "revise_savings"
    return "report"


def build_analysis_graph(
    provider: LLMProvider,
    *,
    checkpointer: BaseCheckpointSaver[Any] | None = None,
) -> CompiledStateGraph[AnalysisState, Any, Any, Any]:
    """7 ajanlı + deterministik Finance Engine LangGraph grafiğini derler."""
    graph: StateGraph[AnalysisState] = StateGraph(AnalysisState)

    graph.add_node("extraction", lambda state: run_extraction_agent(state, provider))
    graph.add_node("categorization", lambda state: run_categorization_agent(state, provider))
    graph.add_node("finance_engine", _run_finance_engine_node)
    graph.add_node("analysis", lambda state: run_analysis_agent(state, provider))
    graph.add_node("risk", lambda state: run_risk_agent(state, provider))
    graph.add_node("savings", lambda state: run_savings_agent(state, provider))
    graph.add_node("critic", lambda state: run_critic_agent(state, provider))
    graph.add_node("report", lambda state: run_report_agent(state, provider))

    graph.add_edge(START, "extraction")
    graph.add_conditional_edges(
        "extraction",
        _should_continue_or_stop,
        {"stop": END, "continue": "categorization"},
    )
    graph.add_conditional_edges(
        "categorization",
        _should_continue_or_stop,
        {"stop": END, "continue": "finance_engine"},
    )
    graph.add_conditional_edges(
        "finance_engine",
        _should_continue_or_stop,
        {"stop": END, "continue": "analysis"},
    )
    graph.add_conditional_edges(
        "analysis",
        _should_continue_or_stop,
        {"stop": END, "continue": "risk"},
    )
    graph.add_conditional_edges(
        "risk",
        _should_continue_or_stop,
        {"stop": END, "continue": "savings"},
    )
    graph.add_conditional_edges(
        "savings",
        _should_continue_or_stop,
        {"stop": END, "continue": "critic"},
    )
    graph.add_conditional_edges(
        "critic",
        _route_after_critic,
        {"stop": END, "revise_savings": "savings", "report": "report"},
    )
    graph.add_edge("report", END)

    active_checkpointer = checkpointer if checkpointer is not None else _DEFAULT_CHECKPOINTER
    return graph.compile(checkpointer=active_checkpointer)


def run_analysis_workflow(
    raw_text: str,
    *,
    job_id: str,
    user_id: str,
    currency: CurrencyCode = "TRY",
    period_start: date | None = None,
    period_end: date | None = None,
    reference_date: date | None = None,
    provider: LLMProvider | None = None,
    clarifications: Sequence[str] | None = None,
    previous_transactions: Sequence[FinanceTransactionInput] | None = None,
    budgets: Sequence[BudgetInput] | None = None,
    goals: Sequence[SavingsGoalInput] | None = None,
    checkpointer: BaseCheckpointSaver[Any] | None = None,
) -> AnalysisState:
    """Tam 7 ajanlı finans analiz iş akışını `thread_id=str(job_id)` ile çalıştırır."""
    initial_state = AnalysisState(
        job_id=str(job_id),
        user_id=str(user_id),
        raw_text=raw_text,
        currency=currency,
        period_start=period_start,
        period_end=period_end,
        reference_date=reference_date,
        clarifications=list(clarifications) if clarifications else [],
        previous_transactions=(
            list(previous_transactions) if previous_transactions is not None else None
        ),
        budgets=list(budgets) if budgets else [],
        goals=list(goals) if goals else [],
    )

    try:
        resolved_provider = provider if provider is not None else get_llm_provider()
    except LLMProviderError as exc:
        return initial_state.model_copy(
            update={
                "status": "failed",
                "current_step": "provider_init",
                "errors": [f"provider_init:{exc.code}"],
            }
        )

    compiled = build_analysis_graph(resolved_provider, checkpointer=checkpointer)
    config: Any = {"configurable": {"thread_id": str(job_id)}}

    try:
        final_raw = compiled.invoke(initial_state, config=config)
    except LLMProviderError as exc:
        return initial_state.model_copy(
            update={
                "status": "failed",
                "current_step": "workflow",
                "errors": [f"workflow:{exc.code}"],
            }
        )

    if isinstance(final_raw, AnalysisState):
        return final_raw
    return AnalysisState.model_validate(final_raw)
