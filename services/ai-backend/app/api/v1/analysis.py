"""Çok ajanlı analiz işi başlatma, izleme, açıklama ile sürdürme ve iptal uç noktaları."""

import logging
import threading
from collections import OrderedDict
from collections.abc import Sequence
from datetime import UTC, date, datetime
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.agents.state import AnalysisState, PriorityLevel
from app.api.v1._deps import CurrentUserDep, RepoDep, raise_from_repo_error, raise_not_found
from app.finance.models import BudgetInput, SavingsGoalInput
from app.llm.base import LLMProvider
from app.prompts.base import DISCLAIMER_TR
from app.prompts.pii import strip_pii
from app.repositories.store import (
    FinanceRepository,
    RepositoryConflictError,
    RepositoryValidationError,
)
from app.schemas.analysis import (
    AgentTraceDTO,
    AnalysisClarificationRequest,
    AnalysisCreateRequest,
    AnalysisErrorDTO,
    AnalysisInsightDTO,
    AnalysisJobDTO,
    AnalysisJobStatus,
    AnalysisRiskDTO,
    ExtractedItemDTO,
    RecommendationDTO,
)
from app.schemas.common import CurrencyCode
from app.schemas.finance import TransactionCreate
from app.security.rate_limit import enforce_rate_limit
from app.security.sanitizer import neutralize_csv_cell, redact_log_text
from app.services.csv_import import compute_transaction_external_hash
from app.workflows.graph import run_analysis_workflow

logger = logging.getLogger("ai_finance_backend.analysis")
router = APIRouter()

_PRIORITY_TO_INT: dict[PriorityLevel, int] = {
    "high": 1,
    "medium": 3,
    "low": 5,
}


class _ContinuationContext:
    def __init__(
        self,
        *,
        redacted_text: str,
        currency: CurrencyCode,
        period_start: date | None,
        period_end: date | None,
        clarifications: list[str],
    ) -> None:
        self.redacted_text = redacted_text
        self.currency = currency
        self.period_start = period_start
        self.period_end = period_end
        self.clarifications = list(clarifications)


class _AnalysisContinuationCache:
    """`needs_input` işlerini PII maskelenmiş metinle sürdürmek için sınırlı bellek içi önbellek."""

    def __init__(self, max_entries: int = 200) -> None:
        self._max_entries = max_entries
        self._lock = threading.Lock()
        self._items: OrderedDict[tuple[UUID, UUID], _ContinuationContext] = OrderedDict()

    def put(self, user_id: UUID, job_id: UUID, ctx: _ContinuationContext) -> None:
        key = (user_id, job_id)
        with self._lock:
            self._items[key] = ctx
            self._items.move_to_end(key)
            while len(self._items) > self._max_entries:
                self._items.popitem(last=False)

    def get(self, user_id: UUID, job_id: UUID) -> _ContinuationContext | None:
        key = (user_id, job_id)
        with self._lock:
            ctx = self._items.get(key)
            if ctx is None:
                return None
            self._items.move_to_end(key)
            return ctx

    def pop(self, user_id: UUID, job_id: UUID) -> None:
        with self._lock:
            self._items.pop((user_id, job_id), None)


_CONTINUATION_CACHE = _AnalysisContinuationCache()


def get_workflow_provider() -> LLMProvider | None:
    """Analiz grafiği için opsiyonel LLM sağlayıcı bağımlılığı (testlerde override edilebilir)."""
    return None


ProviderDep = Annotated[LLMProvider | None, Depends(get_workflow_provider)]


def _map_workflow_status(state_status: str) -> tuple[AnalysisJobStatus, bool, bool]:
    """LangGraph durumunu DB kısıtına uyumlu `(job_status, completed, needs_user_review)` yapar."""
    if state_status == "needs_input":
        return "needs_input", False, True
    if state_status == "needs_review":
        return "completed", True, True
    if state_status == "completed":
        return "completed", True, False
    if state_status == "cancelled":
        return "cancelled", True, False
    return "failed", True, True


def _build_extracted_items(state: AnalysisState) -> list[ExtractedItemDTO]:
    if state.extraction is None:
        return []
    cat_map = {c.temp_id: c for c in state.categorization.items} if state.categorization else {}
    items: list[ExtractedItemDTO] = []
    for item in state.extraction.items:
        cat = cat_map.get(item.temp_id)
        items.append(
            ExtractedItemDTO(
                item_id=item.temp_id,
                type=item.type,
                description=neutralize_csv_cell(item.description),
                amount_minor=item.amount_minor,
                currency=item.currency,
                occurred_date=item.occurred_at.isoformat() if item.occurred_at else None,
                category_slug=cat.category_slug if cat is not None else None,
                is_approximate=item.is_approximate,
                duplicate_candidate=item.duplicate_candidate,
                confidence=str(cat.confidence) if cat is not None else "0.00",
                needs_review=bool(item.needs_clarification or (cat and cat.needs_review)),
            )
        )
    for idx, goal in enumerate(state.extraction.goals, start=1):
        items.append(
            ExtractedItemDTO(
                item_id=f"goal-{idx}",
                type="saving_goal",
                description=neutralize_csv_cell(goal.title),
                amount_minor=goal.target_minor,
                currency=goal.currency,
                occurred_date=goal.target_date.isoformat() if goal.target_date else None,
                category_slug="tasarruf",
                is_approximate=goal.is_approximate,
                duplicate_candidate=False,
                confidence="1.00",
                needs_review=goal.target_minor is None,
            )
        )
    return items


def _persist_workflow_state(
    *,
    repo: FinanceRepository,
    user_id: UUID,
    job_id: UUID,
    state: AnalysisState,
    save_extracted_transactions: bool,
) -> AnalysisJobDTO:
    job_status, is_completed, default_needs_review = _map_workflow_status(state.status)

    extracted_items = _build_extracted_items(state)
    metrics_dict: dict[str, Any] = (
        state.metrics.model_dump(mode="json") if state.metrics is not None else {}
    )

    insights_json: list[dict[str, Any]] = []
    if state.analysis is not None:
        for idx, ins in enumerate(state.analysis.insights, start=1):
            insights_json.append(
                AnalysisInsightDTO(
                    title=f"Gözlem {idx}",
                    observation=ins.observation,
                    interpretation=ins.interpretation,
                    metric_ref=ins.evidence_metric,
                ).model_dump(mode="json")
            )

    risks_json: list[dict[str, Any]] = []
    if state.risk is not None:
        for flag in state.risk.flags:
            risks_json.append(
                AnalysisRiskDTO(
                    code=flag.code,
                    severity=flag.severity,
                    evidence=flag.evidence_metric,
                    message_tr=flag.explanation_tr,
                ).model_dump(mode="json")
            )
    elif state.metrics is not None:
        for sig in state.metrics.risk_signals:
            risks_json.append(
                AnalysisRiskDTO(
                    code=sig.code,
                    severity=sig.severity,
                    evidence=sig.evidence_metric,
                    message_tr=sig.message_tr,
                ).model_dump(mode="json")
            )

    recs_dto: list[RecommendationDTO] = []
    if state.savings is not None:
        for rec in state.savings.recommendations:
            recs_dto.append(
                RecommendationDTO(
                    title=rec.title_tr,
                    rationale=rec.rationale,
                    action=rec.action,
                    estimated_impact_minor=rec.estimated_monthly_saving_minor,
                    difficulty=rec.difficulty,
                    priority=_PRIORITY_TO_INT.get(rec.priority, 3),
                    target_date=None,
                    user_status="pending",
                )
            )

    errors_dto = [
        AnalysisErrorDTO(
            code=err,
            message="Analiz adımı sırasında hata oluştu.",
        )
        for err in state.errors
    ]

    critic_status = state.critic.status if state.critic is not None else None
    needs_review = default_needs_review or (
        critic_status is not None and critic_status != "approved"
    )
    quality_issues = list(state.critic.issues) if state.critic is not None else []
    report_summary = state.report.executive_summary_tr if state.report is not None else None
    disclaimer = state.report.disclaimer_tr if state.report is not None else DISCLAIMER_TR

    summary_json: dict[str, Any] = {
        "clarification_questions": list(state.clarification_questions),
        "extracted_items": [item.model_dump(mode="json") for item in extracted_items],
        "report_summary": report_summary,
        "quality_issues": quality_issues,
        "errors": [err.model_dump(mode="json") for err in errors_dto],
    }

    error_code = state.errors[0][:120] if (job_status == "failed" and state.errors) else None
    repo.save_analysis_result(
        user_id,
        job_id,
        summary_json=summary_json,
        metrics_json=metrics_dict,
        insights_json=insights_json,
        risks_json=risks_json,
        critic_status=critic_status,
        needs_user_review=needs_review,
        disclaimer=disclaimer,
    )
    repo.replace_job_recommendations(user_id, job_id, recs_dto)

    traces_dto = [
        AgentTraceDTO(
            agent_name=t.agent_name,
            model_provider=t.model_provider,
            model_id=t.model_id,
            status=t.status,
            latency_ms=t.latency_ms,
            input_tokens=t.input_tokens,
            output_tokens=t.output_tokens,
            estimated_cost_usd=str(t.estimated_cost_usd),
        )
        for t in state.traces
    ]
    input_hashes = [t.input_hash for t in state.traces]
    repo.save_agent_runs(user_id, job_id, traces_dto, input_hashes=input_hashes)

    saved_count = 0
    if save_extracted_transactions and state.metrics is not None and state.finance_transactions:
        for tx in state.finance_transactions:
            safe_desc = neutralize_csv_cell(tx.description)[:240]
            ext_hash = compute_transaction_external_hash(
                occurred_at=tx.occurred_at.isoformat(),
                amount_minor=tx.amount_minor,
                currency=tx.currency,
                tx_type=tx.type,
                description=safe_desc,
            )
            try:
                repo.create_transaction(
                    user_id,
                    TransactionCreate(
                        category_slug=tx.category_slug,
                        type=tx.type,
                        description=safe_desc,
                        amount_minor=tx.amount_minor,
                        currency=tx.currency,
                        occurred_at=tx.occurred_at,
                        is_approximate=tx.is_approximate,
                        source="ai_extraction",
                        external_hash=ext_hash,
                    ),
                )
                saved_count += 1
            except RepositoryConflictError:
                continue

    updated = repo.update_analysis_job(
        user_id,
        job_id,
        status=job_status,
        currency=state.currency,
        error_code=error_code,
        completed=is_completed,
    )
    repo.create_audit_event(
        user_id,
        event_type="analysis_executed",
        resource_type="analysis_job",
        resource_id=str(job_id),
        metadata_json={
            "status": job_status,
            "extracted_item_count": len(extracted_items),
            "saved_transactions_count": saved_count,
            "save_requested": save_extracted_transactions,
            "prompt_injection_detected": state.prompt_injection_detected,
        },
    )
    if updated is None:
        raise_not_found("Analiz işi bulunamadı.")
    return updated


def _load_budget_and_goal_inputs(
    repo: FinanceRepository,
    user_id: UUID,
    currency: CurrencyCode,
    period_start: date | None,
    period_end: date | None,
) -> tuple[list[BudgetInput], list[SavingsGoalInput]]:
    ref_date = period_end or period_start or datetime.now(UTC).date()
    budgets = repo.list_budgets(
        user_id,
        period_year=ref_date.year,
        period_month=ref_date.month,
        currency=currency,
    )
    goals = [g for g in repo.list_goals(user_id, currency=currency) if g.status == "active"]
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
    return budget_inputs, goal_inputs


def _run_and_persist(
    *,
    repo: FinanceRepository,
    user_id: UUID,
    job_id: UUID,
    raw_text: str,
    currency: CurrencyCode,
    period_start: date | None,
    period_end: date | None,
    clarifications: Sequence[str],
    save_extracted_transactions: bool,
    provider: LLMProvider | None,
) -> AnalysisJobDTO:
    budget_inputs, goal_inputs = _load_budget_and_goal_inputs(
        repo, user_id, currency, period_start, period_end
    )
    ref_date = period_end or period_start or datetime.now(UTC).date()
    logger.info("analysis_workflow_start job_id=%s input=%s", job_id, redact_log_text(raw_text))
    state = run_analysis_workflow(
        raw_text,
        job_id=str(job_id),
        user_id=str(user_id),
        currency=currency,
        period_start=period_start,
        period_end=period_end,
        reference_date=ref_date,
        provider=provider,
        clarifications=clarifications,
        budgets=budget_inputs,
        goals=goal_inputs,
    )

    result_dto = _persist_workflow_state(
        repo=repo,
        user_id=user_id,
        job_id=job_id,
        state=state,
        save_extracted_transactions=save_extracted_transactions,
    )
    if result_dto.status == "needs_input":
        redacted_text, _ = strip_pii(raw_text)
        _CONTINUATION_CACHE.put(
            user_id,
            job_id,
            _ContinuationContext(
                redacted_text=redacted_text,
                currency=state.currency,
                period_start=period_start,
                period_end=period_end,
                clarifications=list(clarifications),
            ),
        )
    else:
        _CONTINUATION_CACHE.pop(user_id, job_id)
    return result_dto


@router.post(
    "",
    response_model=AnalysisJobDTO,
    dependencies=[Depends(enforce_rate_limit)],
    summary="Çok ajanlı finans analizini başlatır",
)
def create_analysis(
    payload: AnalysisCreateRequest,
    current_user: CurrentUserDep,
    repo: RepoDep,
    provider: ProviderDep,
) -> AnalysisJobDTO:
    """7 ajanlı + deterministik analiz iş akışını çalıştırır ve sonucu kaydeder.

    `save_extracted_transactions=True` verilmediği sürece çıkarılan işlemler
    `transactions` tablosuna otomatik olarak yazılmaz.
    """
    if payload.idempotency_key is not None:
        existing = repo.get_analysis_job_by_idempotency(
            current_user.user_id, payload.idempotency_key
        )
        if existing is not None:
            return existing

    job_id = uuid4()
    try:
        repo.create_analysis_job(
            current_user.user_id,
            status="running",
            input_type=payload.input_type,
            currency=payload.currency,
            period_start=payload.period_start,
            period_end=payload.period_end,
            idempotency_key=payload.idempotency_key,
            workflow_run_id=str(job_id),
            job_id=job_id,
        )
    except (RepositoryConflictError, RepositoryValidationError) as exc:
        if payload.idempotency_key is not None:
            existing = repo.get_analysis_job_by_idempotency(
                current_user.user_id, payload.idempotency_key
            )
            if existing is not None:
                return existing
        raise_from_repo_error(exc)

    return _run_and_persist(
        repo=repo,
        user_id=current_user.user_id,
        job_id=job_id,
        raw_text=payload.raw_text,
        currency=payload.currency,
        period_start=payload.period_start,
        period_end=payload.period_end,
        clarifications=payload.clarifications,
        save_extracted_transactions=payload.save_extracted_transactions,
        provider=provider,
    )


@router.get("", response_model=list[AnalysisJobDTO], summary="Analiz işlerini listeler")
def list_analyses(
    current_user: CurrentUserDep,
    repo: RepoDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[AnalysisJobDTO]:
    """Doğrulanmış kullanıcıya ait analiz işlerini en yeniden eskiye listeler."""
    return repo.list_analysis_jobs(current_user.user_id, limit=limit, offset=offset)


@router.get("/{job_id}", response_model=AnalysisJobDTO, summary="Analiz işi detayını döndürür")
def get_analysis(
    job_id: UUID,
    current_user: CurrentUserDep,
    repo: RepoDep,
) -> AnalysisJobDTO:
    """Yalnızca aktif kullanıcıya ait analiz işini döndürür; aksi durumda 404 verir."""
    job = repo.get_analysis_job(current_user.user_id, job_id)
    if job is None:
        raise_not_found("Analiz işi bulunamadı.")
    return job


@router.post(
    "/{job_id}/clarifications",
    response_model=AnalysisJobDTO,
    dependencies=[Depends(enforce_rate_limit)],
    summary="`needs_input` analiz işini ek açıklamalarla sürdürür",
)
def submit_clarifications(
    job_id: UUID,
    payload: AnalysisClarificationRequest,
    current_user: CurrentUserDep,
    repo: RepoDep,
    provider: ProviderDep,
) -> AnalysisJobDTO:
    """Eksik bilgi nedeniyle bekleyen analiz işini kullanıcı yanıtlarıyla yeniden çalıştırır."""
    job = repo.get_analysis_job(current_user.user_id, job_id)
    if job is None:
        raise_not_found("Analiz işi bulunamadı.")
    if job.status != "needs_input":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Yalnızca ek bilgi bekleyen (needs_input) analiz işleri yanıtlanabilir.",
        )

    ctx = _CONTINUATION_CACHE.get(current_user.user_id, job_id)
    sanitized_answers = [strip_pii(ans)[0] for ans in payload.answers]
    if ctx is not None:
        merged_clarifications = [*ctx.clarifications, *sanitized_answers]
        combined_text = f"{ctx.redacted_text}\nEk kullanıcı açıklamaları: " + " | ".join(
            merged_clarifications
        )
        currency = ctx.currency
        period_start = ctx.period_start
        period_end = ctx.period_end
    else:
        merged_clarifications = sanitized_answers
        combined_text = "Ek kullanıcı açıklamaları: " + " | ".join(merged_clarifications)
        currency = job.currency
        period_start = date.fromisoformat(job.period_start) if job.period_start else None
        period_end = date.fromisoformat(job.period_end) if job.period_end else None

    repo.update_analysis_job(current_user.user_id, job_id, status="running")
    return _run_and_persist(
        repo=repo,
        user_id=current_user.user_id,
        job_id=job_id,
        raw_text=combined_text,
        currency=currency,
        period_start=period_start,
        period_end=period_end,
        clarifications=merged_clarifications,
        save_extracted_transactions=payload.save_extracted_transactions,
        provider=provider,
    )


@router.post("/{job_id}/cancel", response_model=AnalysisJobDTO, summary="Analiz işini iptal eder")
def cancel_analysis(
    job_id: UUID,
    current_user: CurrentUserDep,
    repo: RepoDep,
) -> AnalysisJobDTO:
    """Devam eden veya bilgi bekleyen analiz işini iptal eder."""
    job = repo.get_analysis_job(current_user.user_id, job_id)
    if job is None:
        raise_not_found("Analiz işi bulunamadı.")
    if job.status == "cancelled":
        return job
    if job.status in {"completed", "failed"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Tamamlanmış veya başarısız analiz işi iptal edilemez.",
        )

    _CONTINUATION_CACHE.pop(current_user.user_id, job_id)
    updated = repo.update_analysis_job(
        current_user.user_id,
        job_id,
        status="cancelled",
        completed=True,
    )
    if updated is None:
        raise_not_found("Analiz işi bulunamadı.")
    repo.create_audit_event(
        current_user.user_id,
        event_type="analysis_cancelled",
        resource_type="analysis_job",
        resource_id=str(job_id),
    )
    return updated
