"""Kullanıcı kapsamlı (RLS uyumlu) repository protokolü, bellek içi ve PostgREST katmanı."""

import logging
import threading
from collections.abc import Generator, Sequence
from datetime import UTC, date, datetime
from typing import Annotated, Any, Protocol
from uuid import UUID, uuid4, uuid5

import httpx
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings, get_settings
from app.prompts.base import (
    DISCLAIMER_TR,
    SEEDED_CATEGORY_LABELS_TR,
    SEEDED_CATEGORY_SLUGS,
    CategorySlug,
)
from app.schemas.account import AuditEventRecord, UserConsentCreate, UserConsentRecord
from app.schemas.analysis import (
    AgentTraceDTO,
    AnalysisErrorDTO,
    AnalysisInputType,
    AnalysisInsightDTO,
    AnalysisJobDTO,
    AnalysisJobStatus,
    AnalysisQualityDTO,
    AnalysisRiskDTO,
    AnalysisSummaryDTO,
    CriticDecision,
    ExtractedItemDTO,
    RecommendationDTO,
    RecommendationStatus,
)
from app.schemas.common import CurrencyCode
from app.schemas.finance import (
    BudgetCreate,
    BudgetRecord,
    BudgetUpdate,
    CategoryKind,
    CategoryRecord,
    CategoryTotalDTO,
    SavingsGoalCreate,
    SavingsGoalRecord,
    SavingsGoalUpdate,
    TransactionCreate,
    TransactionRecord,
    TransactionType,
    TransactionUpdate,
)
from app.schemas.reports import ReportRecordDTO

logger = logging.getLogger("ai_finance_backend.repository")

_SYSTEM_CATEGORY_NAMESPACE = UUID("8b7d4e2a-91f3-4d62-a8c0-5e1b2c3d4f01")
_bearer_scheme = HTTPBearer(auto_error=False)
_POOLED_CLIENTS_LOCK = threading.Lock()
_POOLED_CLIENTS: dict[tuple[str, float], httpx.Client] = {}
_POOLED_CLIENT_LIMITS = httpx.Limits(
    max_connections=20,
    max_keepalive_connections=10,
    keepalive_expiry=30.0,
)


def _get_pooled_httpx_client(base_url: str, timeout_seconds: float) -> httpx.Client:
    """`(base_url, timeout_seconds)` anahtarıyla thread-safe keep-alive HTTP istemcisi döndürür.

    Paylaşımlı istemci üzerinde hiçbir kullanıcıya ait `Authorization` veya `apikey` başlığı
    tutulmaz; kimlik doğrulama başlıkları her istekte `headers=` ile iletilir.
    """
    key = (base_url, float(timeout_seconds))
    with _POOLED_CLIENTS_LOCK:
        pooled = _POOLED_CLIENTS.get(key)
        if pooled is None or pooled.is_closed:
            pooled = httpx.Client(
                limits=_POOLED_CLIENT_LIMITS,
                timeout=timeout_seconds,
            )
            _POOLED_CLIENTS[key] = pooled
        return pooled


_CATEGORY_KINDS: dict[CategorySlug, CategoryKind] = {
    "konut-kira": "expense",
    "faturalar": "expense",
    "market-gida": "expense",
    "restoran-disarida-yemek": "expense",
    "ulasim": "expense",
    "saglik": "expense",
    "egitim": "expense",
    "cocuk-aile": "expense",
    "giyim-kisisel-bakim": "expense",
    "eglence": "expense",
    "abonelikler": "expense",
    "borc-kredi-odemesi": "debt_payment",
    "tasarruf": "saving",
    "vergi-resmi-odeme": "expense",
    "diger": "both",
    "gelir-maas": "income",
}

_ESSENTIAL_SLUGS: frozenset[CategorySlug] = frozenset(
    {
        "konut-kira",
        "faturalar",
        "market-gida",
        "ulasim",
        "saglik",
        "egitim",
        "cocuk-aile",
        "borc-kredi-odemesi",
        "vergi-resmi-odeme",
    }
)

_COLOR_TOKENS: dict[CategorySlug, str] = {
    "konut-kira": "slate",
    "faturalar": "sky",
    "market-gida": "emerald",
    "restoran-disarida-yemek": "amber",
    "ulasim": "indigo",
    "saglik": "rose",
    "egitim": "violet",
    "cocuk-aile": "pink",
    "giyim-kisisel-bakim": "fuchsia",
    "eglence": "orange",
    "abonelikler": "purple",
    "borc-kredi-odemesi": "red",
    "tasarruf": "teal",
    "vergi-resmi-odeme": "stone",
    "diger": "zinc",
    "gelir-maas": "green",
}


class RepositoryError(Exception):
    """Repository katmanı genel hatası."""


class RepositoryConflictError(RepositoryError):
    """Benzersizlik kısıtı ihlalinde fırlatılır (HTTP 409)."""


class RepositoryValidationError(RepositoryError):
    """Geçersiz referans veya kısıt ihlalinde fırlatılır (HTTP 400)."""


class RepositoryNotConfiguredError(HTTPException):
    """Supabase PostgREST ayarları eksik olduğunda 503 döndüren hata."""

    error_code: str = "REPOSITORY_NOT_CONFIGURED"

    def __init__(
        self,
        detail: str = "Veritabanı servisi henüz yapılandırılmadı.",
    ) -> None:
        super().__init__(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=detail)


class RepositoryUnavailableError(HTTPException):
    """Supabase PostgREST erişilemediğinde 503 döndüren hata."""

    error_code: str = "SERVICE_UNAVAILABLE"

    def __init__(
        self,
        detail: str = "Veritabanı servisine şu anda ulaşılamıyor.",
    ) -> None:
        super().__init__(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=detail)


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _date_only(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    return text[:10]


def _default_system_categories() -> list[CategoryRecord]:
    return [
        CategoryRecord(
            id=uuid5(_SYSTEM_CATEGORY_NAMESPACE, slug),
            slug=slug,
            name=SEEDED_CATEGORY_LABELS_TR[slug],
            kind=_CATEGORY_KINDS[slug],
            is_system=True,
            is_essential=slug in _ESSENTIAL_SLUGS,
            color_token=_COLOR_TOKENS[slug],
        )
        for slug in SEEDED_CATEGORY_SLUGS
    ]


def _build_analysis_job_dto(
    job_row: dict[str, Any],
    result_row: dict[str, Any] | None,
    rec_rows: Sequence[dict[str, Any]],
    run_rows: Sequence[dict[str, Any]],
) -> AnalysisJobDTO:
    summary_payload = (result_row or {}).get("summary_json")
    summary_dict: dict[str, Any] = summary_payload if isinstance(summary_payload, dict) else {}
    metrics_payload = (result_row or {}).get("metrics_json")
    metrics_dict: dict[str, Any] = metrics_payload if isinstance(metrics_payload, dict) else {}
    insights_raw = (result_row or {}).get("insights_json")
    risks_raw = (result_row or {}).get("risks_json")

    summary_dto: AnalysisSummaryDTO | None = None
    if metrics_dict and "total_income_minor" in metrics_dict:
        summary_dto = AnalysisSummaryDTO(
            total_income_minor=int(metrics_dict.get("total_income_minor", 0)),
            total_expense_minor=int(metrics_dict.get("total_expense_minor", 0)),
            total_debt_payment_minor=int(metrics_dict.get("total_debt_payment_minor", 0)),
            total_saving_minor=int(metrics_dict.get("total_saving_minor", 0)),
            net_cashflow_minor=int(metrics_dict.get("net_cashflow_minor", 0)),
            savings_rate_percent=(
                str(metrics_dict["savings_rate_percent"])
                if metrics_dict.get("savings_rate_percent") is not None
                else None
            ),
            debt_to_income_percent=(
                str(metrics_dict["debt_to_income_percent"])
                if metrics_dict.get("debt_to_income_percent") is not None
                else None
            ),
        )

    categories_raw = metrics_dict.get("category_totals", [])
    categories = [
        CategoryTotalDTO.model_validate(item)
        for item in (categories_raw if isinstance(categories_raw, list) else [])
    ]

    extracted_raw = summary_dict.get("extracted_items", [])
    extracted_items = [
        ExtractedItemDTO.model_validate(item)
        for item in (extracted_raw if isinstance(extracted_raw, list) else [])
    ]

    insights = [
        AnalysisInsightDTO.model_validate(item)
        for item in (insights_raw if isinstance(insights_raw, list) else [])
    ]
    risks = [
        AnalysisRiskDTO.model_validate(item)
        for item in (risks_raw if isinstance(risks_raw, list) else [])
    ]

    recommendations = [
        RecommendationDTO(
            id=UUID(str(row["id"])),
            title=str(row["title"]),
            rationale=str(row["rationale"]),
            action=str(row["action"]),
            estimated_impact_minor=(
                int(row["estimated_impact_minor"])
                if row.get("estimated_impact_minor") is not None
                else None
            ),
            difficulty=row.get("difficulty") or "medium",
            priority=int(row.get("priority", 3)),
            target_date=_date_only(row.get("target_date")),
            user_status=row.get("user_status") or "pending",
        )
        for row in rec_rows
    ]

    traces: list[AgentTraceDTO] = []
    for run in run_rows:
        token_usage = run.get("token_usage")
        usage_dict = token_usage if isinstance(token_usage, dict) else {}
        traces.append(
            AgentTraceDTO(
                agent_name=str(run.get("agent_name", "")),
                model_provider=str(run.get("model_provider", "")),
                model_id=str(run.get("model_id", "")),
                status=str(run.get("status", "completed")),
                latency_ms=int(run.get("latency_ms") or 0),
                input_tokens=int(usage_dict.get("input_tokens", 0)),
                output_tokens=int(usage_dict.get("output_tokens", 0)),
                estimated_cost_usd=str(run.get("estimated_cost") or "0"),
            )
        )

    quality: AnalysisQualityDTO | None = None
    if result_row is not None:
        raw_issues = summary_dict.get("quality_issues", [])
        quality = AnalysisQualityDTO(
            critic_status=result_row.get("critic_status"),
            needs_user_review=bool(result_row.get("needs_user_review", True)),
            issues=[str(i) for i in raw_issues] if isinstance(raw_issues, list) else [],
        )

    raw_questions = summary_dict.get("clarification_questions", [])
    clarification_questions = (
        [str(q) for q in raw_questions] if isinstance(raw_questions, list) else []
    )

    raw_errors = summary_dict.get("errors", [])
    errors = [
        AnalysisErrorDTO.model_validate(item)
        for item in (raw_errors if isinstance(raw_errors, list) else [])
    ]
    if not errors and job_row.get("error_code"):
        errors = [
            AnalysisErrorDTO(
                code=str(job_row["error_code"]),
                message="Analiz işlemi sırasında hata oluştu.",
            )
        ]

    report_summary_raw = summary_dict.get("report_summary")
    report_summary = str(report_summary_raw) if report_summary_raw is not None else None
    disclaimer = str((result_row or {}).get("disclaimer") or DISCLAIMER_TR)

    return AnalysisJobDTO(
        job_id=UUID(str(job_row["id"])),
        status=job_row["status"],
        currency=job_row.get("currency") or "TRY",
        period_start=_date_only(job_row.get("period_start")),
        period_end=_date_only(job_row.get("period_end")),
        clarification_questions=clarification_questions,
        extracted_items=extracted_items,
        summary=summary_dto,
        categories=categories,
        insights=insights,
        risks=risks,
        recommendations=recommendations,
        quality=quality,
        report_summary=report_summary,
        traces=traces,
        errors=errors,
        disclaimer=disclaimer,
        created_at=str(job_row["created_at"]),
    )


class FinanceRepository(Protocol):
    """Tüm veri kaynakları için kullanıcı kapsamlı (user-scoped) repository arayüzü."""

    def list_categories(self, user_id: UUID) -> list[CategoryRecord]: ...

    def resolve_category(
        self,
        user_id: UUID,
        *,
        category_id: UUID | None = None,
        category_slug: str | None = None,
    ) -> CategoryRecord | None: ...

    def list_transactions(
        self,
        user_id: UUID,
        *,
        currency: CurrencyCode | None = None,
        tx_type: TransactionType | None = None,
        category_slug: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[TransactionRecord]: ...

    def get_transaction(self, user_id: UUID, transaction_id: UUID) -> TransactionRecord | None: ...

    def list_transaction_hashes(self, user_id: UUID) -> set[str]: ...

    def create_transaction(
        self, user_id: UUID, payload: TransactionCreate
    ) -> TransactionRecord: ...

    def update_transaction(
        self, user_id: UUID, transaction_id: UUID, payload: TransactionUpdate
    ) -> TransactionRecord | None: ...

    def delete_transaction(self, user_id: UUID, transaction_id: UUID) -> bool: ...

    def list_budgets(
        self,
        user_id: UUID,
        *,
        period_year: int | None = None,
        period_month: int | None = None,
        currency: CurrencyCode | None = None,
    ) -> list[BudgetRecord]: ...

    def get_budget(self, user_id: UUID, budget_id: UUID) -> BudgetRecord | None: ...

    def create_budget(self, user_id: UUID, payload: BudgetCreate) -> BudgetRecord: ...

    def update_budget(
        self, user_id: UUID, budget_id: UUID, payload: BudgetUpdate
    ) -> BudgetRecord | None: ...

    def delete_budget(self, user_id: UUID, budget_id: UUID) -> bool: ...

    def list_goals(
        self, user_id: UUID, *, currency: CurrencyCode | None = None
    ) -> list[SavingsGoalRecord]: ...

    def get_goal(self, user_id: UUID, goal_id: UUID) -> SavingsGoalRecord | None: ...

    def create_goal(self, user_id: UUID, payload: SavingsGoalCreate) -> SavingsGoalRecord: ...

    def update_goal(
        self, user_id: UUID, goal_id: UUID, payload: SavingsGoalUpdate
    ) -> SavingsGoalRecord | None: ...

    def delete_goal(self, user_id: UUID, goal_id: UUID) -> bool: ...

    def create_analysis_job(
        self,
        user_id: UUID,
        *,
        status: AnalysisJobStatus,
        input_type: AnalysisInputType,
        currency: CurrencyCode,
        period_start: date | None = None,
        period_end: date | None = None,
        idempotency_key: str | None = None,
        workflow_run_id: str | None = None,
        error_code: str | None = None,
        job_id: UUID | None = None,
    ) -> AnalysisJobDTO: ...

    def get_analysis_job_by_idempotency(
        self, user_id: UUID, idempotency_key: str
    ) -> AnalysisJobDTO | None: ...

    def update_analysis_job(
        self,
        user_id: UUID,
        job_id: UUID,
        *,
        status: AnalysisJobStatus,
        currency: CurrencyCode | None = None,
        error_code: str | None = None,
        completed: bool = False,
    ) -> AnalysisJobDTO | None: ...

    def list_analysis_jobs(
        self, user_id: UUID, *, limit: int = 50, offset: int = 0
    ) -> list[AnalysisJobDTO]: ...

    def get_analysis_job(self, user_id: UUID, job_id: UUID) -> AnalysisJobDTO | None: ...

    def save_analysis_result(
        self,
        user_id: UUID,
        job_id: UUID,
        *,
        summary_json: dict[str, Any],
        metrics_json: dict[str, Any],
        insights_json: list[dict[str, Any]],
        risks_json: list[dict[str, Any]],
        critic_status: CriticDecision | None,
        needs_user_review: bool,
        disclaimer: str,
    ) -> None: ...

    def replace_job_recommendations(
        self,
        user_id: UUID,
        job_id: UUID,
        recommendations: Sequence[RecommendationDTO],
    ) -> list[RecommendationDTO]: ...

    def update_recommendation_status(
        self, user_id: UUID, rec_id: UUID, user_status: RecommendationStatus
    ) -> RecommendationDTO | None: ...

    def save_agent_runs(
        self,
        user_id: UUID,
        job_id: UUID,
        traces: Sequence[AgentTraceDTO],
        input_hashes: Sequence[str] | None = None,
    ) -> None: ...

    def create_import_record(
        self,
        user_id: UUID,
        *,
        filename: str,
        total_rows: int,
        imported_rows: int,
        duplicate_rows: int,
        invalid_rows: int,
        status: str = "previewed",
        import_id: UUID | None = None,
    ) -> dict[str, Any]: ...

    def get_import_record(self, user_id: UUID, import_id: UUID) -> dict[str, Any] | None: ...

    def update_import_record(
        self,
        user_id: UUID,
        import_id: UUID,
        *,
        status: str,
        imported_rows: int | None = None,
        duplicate_rows: int | None = None,
        invalid_rows: int | None = None,
    ) -> dict[str, Any] | None: ...

    def list_reports(self, user_id: UUID) -> list[ReportRecordDTO]: ...

    def get_report_with_snapshot(
        self, user_id: UUID, report_id: UUID
    ) -> tuple[ReportRecordDTO, dict[str, Any]] | None: ...

    def create_report(
        self,
        user_id: UUID,
        *,
        title: str,
        job_id: UUID | None,
        period_start: date | None,
        period_end: date | None,
        currency: CurrencyCode,
        snapshot_json: dict[str, Any],
    ) -> ReportRecordDTO: ...

    def delete_report(self, user_id: UUID, report_id: UUID) -> bool: ...

    def list_consents(self, user_id: UUID) -> list[UserConsentRecord]: ...

    def create_consent(self, user_id: UUID, payload: UserConsentCreate) -> UserConsentRecord: ...

    def create_audit_event(
        self,
        user_id: UUID,
        *,
        event_type: str,
        resource_type: str | None = None,
        resource_id: str | None = None,
        metadata_json: dict[str, Any] | None = None,
    ) -> AuditEventRecord: ...

    def list_audit_events(self, user_id: UUID, *, limit: int = 100) -> list[AuditEventRecord]: ...

    def export_user_data(self, user_id: UUID) -> dict[str, Any]: ...


class InMemoryFinanceRepository:
    """Testler ve yerel geliştirme için kullanıcı izolasyonlu bellek içi repository."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._system_categories = _default_system_categories()
        self._user_categories: dict[UUID, dict[str, Any]] = {}
        self._transactions: dict[UUID, dict[str, Any]] = {}
        self._budgets: dict[UUID, dict[str, Any]] = {}
        self._goals: dict[UUID, dict[str, Any]] = {}
        self._analysis_jobs: dict[UUID, dict[str, Any]] = {}
        self._analysis_results: dict[UUID, dict[str, Any]] = {}  # keyed by job_id
        self._recommendations: dict[UUID, dict[str, Any]] = {}
        self._agent_runs: list[dict[str, Any]] = []
        self._imports: dict[UUID, dict[str, Any]] = {}
        self._reports: dict[UUID, dict[str, Any]] = {}
        self._consents: list[dict[str, Any]] = []
        self._audit_events: list[dict[str, Any]] = []

    def list_categories(self, user_id: UUID) -> list[CategoryRecord]:
        with self._lock:
            own = [
                CategoryRecord.model_validate(row)
                for row in self._user_categories.values()
                if row["user_id"] == user_id
            ]
            return [*self._system_categories, *own]

    def resolve_category(
        self,
        user_id: UUID,
        *,
        category_id: UUID | None = None,
        category_slug: str | None = None,
    ) -> CategoryRecord | None:
        categories = self.list_categories(user_id)
        if category_id is not None:
            for cat in categories:
                if cat.id == category_id:
                    return cat
            return None
        if category_slug is not None:
            for cat in categories:
                if cat.slug == category_slug:
                    return cat
            return None
        return None

    def _to_transaction_record(self, user_id: UUID, row: dict[str, Any]) -> TransactionRecord:
        category_slug = row.get("category_slug")
        category_id = row.get("category_id")
        if category_slug is None and category_id is not None:
            cat = self.resolve_category(user_id, category_id=category_id)
            category_slug = cat.slug if cat is not None else None
        return TransactionRecord(
            id=row["id"],
            category_slug=category_slug,
            category_id=category_id,
            type=row["type"],
            description=row["description"],
            amount_minor=row["amount_minor"],
            currency=row["currency"],
            occurred_at=row["occurred_at"],
            is_approximate=row["is_approximate"],
            source=row["source"],
            created_at=row["created_at"],
        )

    def list_transactions(
        self,
        user_id: UUID,
        *,
        currency: CurrencyCode | None = None,
        tx_type: TransactionType | None = None,
        category_slug: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[TransactionRecord]:
        with self._lock:
            rows = [r for r in self._transactions.values() if r["user_id"] == user_id]
            if currency is not None:
                rows = [r for r in rows if r["currency"] == currency]
            if tx_type is not None:
                rows = [r for r in rows if r["type"] == tx_type]
            if category_slug is not None:
                rows = [r for r in rows if r.get("category_slug") == category_slug]
            if date_from is not None:
                floor = date_from.isoformat()
                rows = [r for r in rows if r["occurred_at"] >= floor]
            if date_to is not None:
                ceiling = date_to.isoformat()
                rows = [r for r in rows if r["occurred_at"] <= ceiling]
            rows.sort(key=lambda r: (r["occurred_at"], r["created_at"]), reverse=True)
            sliced = rows[offset : offset + limit]
            return [self._to_transaction_record(user_id, r) for r in sliced]

    def get_transaction(self, user_id: UUID, transaction_id: UUID) -> TransactionRecord | None:
        with self._lock:
            row = self._transactions.get(transaction_id)
            if row is None or row["user_id"] != user_id:
                return None
            return self._to_transaction_record(user_id, row)

    def list_transaction_hashes(self, user_id: UUID) -> set[str]:
        with self._lock:
            return {
                str(r["external_hash"])
                for r in self._transactions.values()
                if r["user_id"] == user_id and r.get("external_hash")
            }

    def create_transaction(self, user_id: UUID, payload: TransactionCreate) -> TransactionRecord:
        with self._lock:
            cat: CategoryRecord | None = None
            if payload.category_id is not None or payload.category_slug is not None:
                cat = self.resolve_category(
                    user_id,
                    category_id=payload.category_id,
                    category_slug=payload.category_slug,
                )
                if cat is None and payload.category_id is not None:
                    raise RepositoryValidationError("Belirtilen kategori bulunamadı.")

            if payload.external_hash:
                for existing in self._transactions.values():
                    if (
                        existing["user_id"] == user_id
                        and existing.get("external_hash") == payload.external_hash
                    ):
                        raise RepositoryConflictError("Bu işlem daha önce içe aktarılmış.")

            tx_id = uuid4()
            now = _now_iso()
            row: dict[str, Any] = {
                "id": tx_id,
                "user_id": user_id,
                "category_id": cat.id if cat is not None else None,
                "category_slug": cat.slug if cat is not None else payload.category_slug,
                "type": payload.type,
                "description": payload.description,
                "amount_minor": payload.amount_minor,
                "currency": payload.currency,
                "occurred_at": payload.occurred_at.isoformat(),
                "is_approximate": payload.is_approximate,
                "source": payload.source,
                "external_hash": payload.external_hash,
                "created_at": now,
                "updated_at": now,
            }
            self._transactions[tx_id] = row
            return self._to_transaction_record(user_id, row)

    def update_transaction(
        self, user_id: UUID, transaction_id: UUID, payload: TransactionUpdate
    ) -> TransactionRecord | None:
        with self._lock:
            row = self._transactions.get(transaction_id)
            if row is None or row["user_id"] != user_id:
                return None

            updates = payload.model_dump(exclude_unset=True)
            if "category_id" in updates or "category_slug" in updates:
                new_cat_id = updates.get("category_id")
                new_cat_slug = updates.get("category_slug")
                if new_cat_id is None and new_cat_slug is None:
                    row["category_id"] = None
                    row["category_slug"] = None
                else:
                    cat = self.resolve_category(
                        user_id,
                        category_id=new_cat_id,
                        category_slug=new_cat_slug,
                    )
                    if cat is None and new_cat_id is not None:
                        raise RepositoryValidationError("Belirtilen kategori bulunamadı.")
                    row["category_id"] = cat.id if cat is not None else None
                    row["category_slug"] = cat.slug if cat is not None else new_cat_slug

            for field in ("type", "description", "amount_minor", "currency", "is_approximate"):
                if field in updates and updates[field] is not None:
                    row[field] = updates[field]
            if "occurred_at" in updates and updates["occurred_at"] is not None:
                row["occurred_at"] = updates["occurred_at"].isoformat()

            row["updated_at"] = _now_iso()
            return self._to_transaction_record(user_id, row)

    def delete_transaction(self, user_id: UUID, transaction_id: UUID) -> bool:
        with self._lock:
            row = self._transactions.get(transaction_id)
            if row is None or row["user_id"] != user_id:
                return False
            del self._transactions[transaction_id]
            return True

    def _to_budget_record(self, row: dict[str, Any]) -> BudgetRecord:
        return BudgetRecord(
            id=row["id"],
            category_slug=row.get("category_slug"),
            category_id=row.get("category_id"),
            period_year=row["period_year"],
            period_month=row["period_month"],
            limit_minor=row["limit_minor"],
            currency=row["currency"],
        )

    def list_budgets(
        self,
        user_id: UUID,
        *,
        period_year: int | None = None,
        period_month: int | None = None,
        currency: CurrencyCode | None = None,
    ) -> list[BudgetRecord]:
        with self._lock:
            rows = [r for r in self._budgets.values() if r["user_id"] == user_id]
            if period_year is not None:
                rows = [r for r in rows if r["period_year"] == period_year]
            if period_month is not None:
                rows = [r for r in rows if r["period_month"] == period_month]
            if currency is not None:
                rows = [r for r in rows if r["currency"] == currency]
            rows.sort(
                key=lambda r: (
                    -r["period_year"],
                    -r["period_month"],
                    r.get("category_slug") or "",
                )
            )
            return [self._to_budget_record(r) for r in rows]

    def get_budget(self, user_id: UUID, budget_id: UUID) -> BudgetRecord | None:
        with self._lock:
            row = self._budgets.get(budget_id)
            if row is None or row["user_id"] != user_id:
                return None
            return self._to_budget_record(row)

    def create_budget(self, user_id: UUID, payload: BudgetCreate) -> BudgetRecord:
        with self._lock:
            cat: CategoryRecord | None = None
            if payload.category_id is not None or payload.category_slug is not None:
                cat = self.resolve_category(
                    user_id,
                    category_id=payload.category_id,
                    category_slug=payload.category_slug,
                )
                if cat is None and payload.category_id is not None:
                    raise RepositoryValidationError("Belirtilen kategori bulunamadı.")

            cat_id = cat.id if cat is not None else None
            cat_slug = cat.slug if cat is not None else payload.category_slug
            for existing in self._budgets.values():
                if (
                    existing["user_id"] == user_id
                    and existing.get("category_id") == cat_id
                    and existing.get("category_slug") == cat_slug
                    and existing["period_year"] == payload.period_year
                    and existing["period_month"] == payload.period_month
                    and existing["currency"] == payload.currency
                ):
                    raise RepositoryConflictError(
                        "Bu dönem ve kategori için zaten bir bütçe limiti tanımlı."
                    )

            budget_id = uuid4()
            now = _now_iso()
            row: dict[str, Any] = {
                "id": budget_id,
                "user_id": user_id,
                "category_id": cat_id,
                "category_slug": cat_slug,
                "period_year": payload.period_year,
                "period_month": payload.period_month,
                "limit_minor": payload.limit_minor,
                "currency": payload.currency,
                "created_at": now,
                "updated_at": now,
            }
            self._budgets[budget_id] = row
            return self._to_budget_record(row)

    def update_budget(
        self, user_id: UUID, budget_id: UUID, payload: BudgetUpdate
    ) -> BudgetRecord | None:
        with self._lock:
            row = self._budgets.get(budget_id)
            if row is None or row["user_id"] != user_id:
                return None
            updates = payload.model_dump(exclude_unset=True)
            for field in ("limit_minor", "period_year", "period_month", "currency"):
                if field in updates and updates[field] is not None:
                    row[field] = updates[field]
            row["updated_at"] = _now_iso()
            return self._to_budget_record(row)

    def delete_budget(self, user_id: UUID, budget_id: UUID) -> bool:
        with self._lock:
            row = self._budgets.get(budget_id)
            if row is None or row["user_id"] != user_id:
                return False
            del self._budgets[budget_id]
            return True

    def _to_goal_record(self, row: dict[str, Any]) -> SavingsGoalRecord:
        return SavingsGoalRecord(
            id=row["id"],
            title=row["title"],
            target_minor=row["target_minor"],
            current_minor=row["current_minor"],
            currency=row["currency"],
            target_date=row.get("target_date"),
            status=row["status"],
        )

    def list_goals(
        self, user_id: UUID, *, currency: CurrencyCode | None = None
    ) -> list[SavingsGoalRecord]:
        with self._lock:
            rows = [r for r in self._goals.values() if r["user_id"] == user_id]
            if currency is not None:
                rows = [r for r in rows if r["currency"] == currency]
            rows.sort(key=lambda r: (r["status"], r.get("target_date") or "9999-12-31"))
            return [self._to_goal_record(r) for r in rows]

    def get_goal(self, user_id: UUID, goal_id: UUID) -> SavingsGoalRecord | None:
        with self._lock:
            row = self._goals.get(goal_id)
            if row is None or row["user_id"] != user_id:
                return None
            return self._to_goal_record(row)

    def create_goal(self, user_id: UUID, payload: SavingsGoalCreate) -> SavingsGoalRecord:
        with self._lock:
            goal_id = uuid4()
            now = _now_iso()
            row: dict[str, Any] = {
                "id": goal_id,
                "user_id": user_id,
                "title": payload.title,
                "target_minor": payload.target_minor,
                "current_minor": payload.current_minor,
                "currency": payload.currency,
                "target_date": payload.target_date.isoformat() if payload.target_date else None,
                "status": payload.status,
                "created_at": now,
                "updated_at": now,
            }
            self._goals[goal_id] = row
            return self._to_goal_record(row)

    def update_goal(
        self, user_id: UUID, goal_id: UUID, payload: SavingsGoalUpdate
    ) -> SavingsGoalRecord | None:
        with self._lock:
            row = self._goals.get(goal_id)
            if row is None or row["user_id"] != user_id:
                return None
            updates = payload.model_dump(exclude_unset=True)
            for field in ("title", "target_minor", "current_minor", "currency", "status"):
                if field in updates and updates[field] is not None:
                    row[field] = updates[field]
            if "target_date" in updates:
                td = updates["target_date"]
                row["target_date"] = td.isoformat() if td is not None else None
            row["updated_at"] = _now_iso()
            return self._to_goal_record(row)

    def delete_goal(self, user_id: UUID, goal_id: UUID) -> bool:
        with self._lock:
            row = self._goals.get(goal_id)
            if row is None or row["user_id"] != user_id:
                return False
            del self._goals[goal_id]
            return True

    def _assemble_job(self, user_id: UUID, job_row: dict[str, Any]) -> AnalysisJobDTO:
        job_id = job_row["id"]
        res = self._analysis_results.get(job_id)
        if res is not None and res["user_id"] != user_id:
            res = None
        recs = [
            r
            for r in self._recommendations.values()
            if r["user_id"] == user_id and r.get("job_id") == job_id
        ]
        recs.sort(key=lambda r: int(r.get("priority", 3)))
        runs = [r for r in self._agent_runs if r["user_id"] == user_id and r["job_id"] == job_id]
        return _build_analysis_job_dto(job_row, res, recs, runs)

    def create_analysis_job(
        self,
        user_id: UUID,
        *,
        status: AnalysisJobStatus,
        input_type: AnalysisInputType,
        currency: CurrencyCode,
        period_start: date | None = None,
        period_end: date | None = None,
        idempotency_key: str | None = None,
        workflow_run_id: str | None = None,
        error_code: str | None = None,
        job_id: UUID | None = None,
    ) -> AnalysisJobDTO:
        with self._lock:
            if idempotency_key is not None:
                for existing in self._analysis_jobs.values():
                    if (
                        existing["user_id"] == user_id
                        and existing.get("idempotency_key") == idempotency_key
                    ):
                        raise RepositoryConflictError(
                            "Bu idempotency_key ile daha önce analiz işi oluşturulmuş."
                        )
            resolved_id = job_id or uuid4()
            now = _now_iso()
            row: dict[str, Any] = {
                "id": resolved_id,
                "user_id": user_id,
                "status": status,
                "input_type": input_type,
                "period_start": period_start.isoformat() if period_start else None,
                "period_end": period_end.isoformat() if period_end else None,
                "currency": currency,
                "idempotency_key": idempotency_key,
                "workflow_run_id": workflow_run_id or str(resolved_id),
                "error_code": error_code,
                "created_at": now,
                "started_at": now,
                "completed_at": None,
                "updated_at": now,
            }
            self._analysis_jobs[resolved_id] = row
            return self._assemble_job(user_id, row)

    def get_analysis_job_by_idempotency(
        self, user_id: UUID, idempotency_key: str
    ) -> AnalysisJobDTO | None:
        with self._lock:
            for row in self._analysis_jobs.values():
                if row["user_id"] == user_id and row.get("idempotency_key") == idempotency_key:
                    return self._assemble_job(user_id, row)
            return None

    def update_analysis_job(
        self,
        user_id: UUID,
        job_id: UUID,
        *,
        status: AnalysisJobStatus,
        currency: CurrencyCode | None = None,
        error_code: str | None = None,
        completed: bool = False,
    ) -> AnalysisJobDTO | None:
        with self._lock:
            row = self._analysis_jobs.get(job_id)
            if row is None or row["user_id"] != user_id:
                return None
            now = _now_iso()
            row["status"] = status
            if currency is not None:
                row["currency"] = currency
            row["error_code"] = error_code
            if completed:
                row["completed_at"] = now
            row["updated_at"] = now
            return self._assemble_job(user_id, row)

    def list_analysis_jobs(
        self, user_id: UUID, *, limit: int = 50, offset: int = 0
    ) -> list[AnalysisJobDTO]:
        with self._lock:
            rows = [r for r in self._analysis_jobs.values() if r["user_id"] == user_id]
            rows.sort(key=lambda r: r["created_at"], reverse=True)
            return [self._assemble_job(user_id, r) for r in rows[offset : offset + limit]]

    def get_analysis_job(self, user_id: UUID, job_id: UUID) -> AnalysisJobDTO | None:
        with self._lock:
            row = self._analysis_jobs.get(job_id)
            if row is None or row["user_id"] != user_id:
                return None
            return self._assemble_job(user_id, row)

    def save_analysis_result(
        self,
        user_id: UUID,
        job_id: UUID,
        *,
        summary_json: dict[str, Any],
        metrics_json: dict[str, Any],
        insights_json: list[dict[str, Any]],
        risks_json: list[dict[str, Any]],
        critic_status: CriticDecision | None,
        needs_user_review: bool,
        disclaimer: str,
    ) -> None:
        with self._lock:
            job = self._analysis_jobs.get(job_id)
            if job is None or job["user_id"] != user_id:
                raise RepositoryValidationError("Analiz işi bulunamadı.")
            now = _now_iso()
            self._analysis_results[job_id] = {
                "id": uuid4(),
                "job_id": job_id,
                "user_id": user_id,
                "summary_json": summary_json,
                "metrics_json": metrics_json,
                "insights_json": insights_json,
                "risks_json": risks_json,
                "critic_status": critic_status,
                "needs_user_review": needs_user_review,
                "disclaimer": disclaimer,
                "created_at": now,
                "updated_at": now,
            }

    def replace_job_recommendations(
        self,
        user_id: UUID,
        job_id: UUID,
        recommendations: Sequence[RecommendationDTO],
    ) -> list[RecommendationDTO]:
        with self._lock:
            stale_ids = [
                rec_id
                for rec_id, r in self._recommendations.items()
                if r["user_id"] == user_id and r.get("job_id") == job_id
            ]
            for rec_id in stale_ids:
                del self._recommendations[rec_id]

            created: list[RecommendationDTO] = []
            now = _now_iso()
            for item in recommendations:
                rec_id = uuid4()
                self._recommendations[rec_id] = {
                    "id": rec_id,
                    "job_id": job_id,
                    "user_id": user_id,
                    "title": item.title,
                    "rationale": item.rationale,
                    "action": item.action,
                    "estimated_impact_minor": item.estimated_impact_minor,
                    "difficulty": item.difficulty,
                    "priority": item.priority,
                    "target_date": item.target_date,
                    "user_status": item.user_status,
                    "created_at": now,
                    "updated_at": now,
                }
                created.append(item.model_copy(update={"id": rec_id}))
            return created

    def update_recommendation_status(
        self, user_id: UUID, rec_id: UUID, user_status: RecommendationStatus
    ) -> RecommendationDTO | None:
        with self._lock:
            row = self._recommendations.get(rec_id)
            if row is None or row["user_id"] != user_id:
                return None
            row["user_status"] = user_status
            row["updated_at"] = _now_iso()
            return RecommendationDTO(
                id=row["id"],
                title=row["title"],
                rationale=row["rationale"],
                action=row["action"],
                estimated_impact_minor=row["estimated_impact_minor"],
                difficulty=row["difficulty"],
                priority=row["priority"],
                target_date=row.get("target_date"),
                user_status=row["user_status"],
            )

    def save_agent_runs(
        self,
        user_id: UUID,
        job_id: UUID,
        traces: Sequence[AgentTraceDTO],
        input_hashes: Sequence[str] | None = None,
    ) -> None:
        with self._lock:
            now = _now_iso()
            for idx, trace in enumerate(traces):
                input_hash = (
                    input_hashes[idx]
                    if input_hashes is not None and idx < len(input_hashes)
                    else None
                )
                self._agent_runs.append(
                    {
                        "id": uuid4(),
                        "job_id": job_id,
                        "user_id": user_id,
                        "agent_name": trace.agent_name,
                        "model_provider": trace.model_provider,
                        "model_id": trace.model_id,
                        "status": trace.status,
                        "input_hash": input_hash,
                        "latency_ms": trace.latency_ms,
                        "token_usage": {
                            "input_tokens": trace.input_tokens,
                            "output_tokens": trace.output_tokens,
                        },
                        "estimated_cost": trace.estimated_cost_usd,
                        "created_at": now,
                    }
                )

    def create_import_record(
        self,
        user_id: UUID,
        *,
        filename: str,
        total_rows: int,
        imported_rows: int,
        duplicate_rows: int,
        invalid_rows: int,
        status: str = "previewed",
        import_id: UUID | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            resolved_id = import_id or uuid4()
            now = _now_iso()
            row: dict[str, Any] = {
                "id": str(resolved_id),
                "user_id": str(user_id),
                "filename": filename,
                "total_rows": total_rows,
                "imported_rows": imported_rows,
                "duplicate_rows": duplicate_rows,
                "invalid_rows": invalid_rows,
                "status": status,
                "created_at": now,
                "updated_at": now,
            }
            self._imports[resolved_id] = row
            return dict(row)

    def get_import_record(self, user_id: UUID, import_id: UUID) -> dict[str, Any] | None:
        with self._lock:
            row = self._imports.get(import_id)
            if row is None or row["user_id"] != str(user_id):
                return None
            return dict(row)

    def update_import_record(
        self,
        user_id: UUID,
        import_id: UUID,
        *,
        status: str,
        imported_rows: int | None = None,
        duplicate_rows: int | None = None,
        invalid_rows: int | None = None,
    ) -> dict[str, Any] | None:
        with self._lock:
            row = self._imports.get(import_id)
            if row is None or row["user_id"] != str(user_id):
                return None
            row["status"] = status
            if imported_rows is not None:
                row["imported_rows"] = imported_rows
            if duplicate_rows is not None:
                row["duplicate_rows"] = duplicate_rows
            if invalid_rows is not None:
                row["invalid_rows"] = invalid_rows
            row["updated_at"] = _now_iso()
            return dict(row)

    def _to_report_record(self, row: dict[str, Any]) -> ReportRecordDTO:
        return ReportRecordDTO(
            id=row["id"],
            job_id=row.get("job_id"),
            title=row["title"],
            period_start=row.get("period_start"),
            period_end=row.get("period_end"),
            currency=row["currency"],
            created_at=row["created_at"],
        )

    def list_reports(self, user_id: UUID) -> list[ReportRecordDTO]:
        with self._lock:
            rows = [r for r in self._reports.values() if r["user_id"] == user_id]
            rows.sort(key=lambda r: r["created_at"], reverse=True)
            return [self._to_report_record(r) for r in rows]

    def get_report_with_snapshot(
        self, user_id: UUID, report_id: UUID
    ) -> tuple[ReportRecordDTO, dict[str, Any]] | None:
        with self._lock:
            row = self._reports.get(report_id)
            if row is None or row["user_id"] != user_id:
                return None
            return self._to_report_record(row), dict(row.get("snapshot_json", {}))

    def create_report(
        self,
        user_id: UUID,
        *,
        title: str,
        job_id: UUID | None,
        period_start: date | None,
        period_end: date | None,
        currency: CurrencyCode,
        snapshot_json: dict[str, Any],
    ) -> ReportRecordDTO:
        with self._lock:
            if job_id is not None:
                job = self._analysis_jobs.get(job_id)
                if job is None or job["user_id"] != user_id:
                    raise RepositoryValidationError("İlişkili analiz işi bulunamadı.")
            report_id = uuid4()
            now = _now_iso()
            row: dict[str, Any] = {
                "id": report_id,
                "user_id": user_id,
                "job_id": job_id,
                "title": title,
                "period_start": period_start.isoformat() if period_start else None,
                "period_end": period_end.isoformat() if period_end else None,
                "currency": currency,
                "storage_path": None,
                "snapshot_json": dict(snapshot_json),
                "created_at": now,
            }
            self._reports[report_id] = row
            return self._to_report_record(row)

    def delete_report(self, user_id: UUID, report_id: UUID) -> bool:
        with self._lock:
            row = self._reports.get(report_id)
            if row is None or row["user_id"] != user_id:
                return False
            del self._reports[report_id]
            return True

    def list_consents(self, user_id: UUID) -> list[UserConsentRecord]:
        with self._lock:
            rows = [r for r in self._consents if r["user_id"] == user_id]
            rows.sort(key=lambda r: r["accepted_at"], reverse=True)
            return [UserConsentRecord.model_validate(r) for r in rows]

    def create_consent(self, user_id: UUID, payload: UserConsentCreate) -> UserConsentRecord:
        with self._lock:
            now = _now_iso()
            row: dict[str, Any] = {
                "id": uuid4(),
                "user_id": user_id,
                "consent_type": payload.consent_type,
                "version": payload.version,
                "accepted": payload.accepted,
                "accepted_at": now,
                "created_at": now,
            }
            self._consents.append(row)
            return UserConsentRecord.model_validate(row)

    def create_audit_event(
        self,
        user_id: UUID,
        *,
        event_type: str,
        resource_type: str | None = None,
        resource_id: str | None = None,
        metadata_json: dict[str, Any] | None = None,
    ) -> AuditEventRecord:
        with self._lock:
            now = _now_iso()
            row: dict[str, Any] = {
                "id": uuid4(),
                "user_id": user_id,
                "event_type": event_type,
                "resource_type": resource_type,
                "resource_id": resource_id,
                "metadata_json": dict(metadata_json) if metadata_json else {},
                "created_at": now,
            }
            self._audit_events.append(row)
            return AuditEventRecord.model_validate(row)

    def list_audit_events(self, user_id: UUID, *, limit: int = 100) -> list[AuditEventRecord]:
        with self._lock:
            rows = [r for r in self._audit_events if r["user_id"] == user_id]
            rows.sort(key=lambda r: r["created_at"], reverse=True)
            return [AuditEventRecord.model_validate(r) for r in rows[:limit]]

    def export_user_data(self, user_id: UUID) -> dict[str, Any]:
        with self._lock:
            return {
                "categories": [
                    cat.model_dump(mode="json")
                    for cat in self.list_categories(user_id)
                    if not cat.is_system
                ],
                "transactions": [
                    tx.model_dump(mode="json")
                    for tx in self.list_transactions(user_id, limit=100000)
                ],
                "budgets": [b.model_dump(mode="json") for b in self.list_budgets(user_id)],
                "savings_goals": [g.model_dump(mode="json") for g in self.list_goals(user_id)],
                "analysis_jobs": [
                    j.model_dump(mode="json") for j in self.list_analysis_jobs(user_id, limit=10000)
                ],
                "imports": [
                    dict(r) for r in self._imports.values() if r["user_id"] == str(user_id)
                ],
                "reports": [r.model_dump(mode="json") for r in self.list_reports(user_id)],
                "user_consents": [c.model_dump(mode="json") for c in self.list_consents(user_id)],
                "audit_events": [
                    e.model_dump(mode="json") for e in self.list_audit_events(user_id, limit=10000)
                ],
            }


class SupabaseRestRepository:
    """Supabase PostgREST API üzerinden çağıranın kendi JWT'siyle RLS zorunlu repository.

    `SUPABASE_SERVICE_ROLE_KEY` hiçbir koşulda kullanılmaz; her sorgu çağıranın
    `Authorization: Bearer <user_access_token>` başlığı ile gönderilir.
    """

    def __init__(
        self,
        *,
        supabase_url: str,
        publishable_key: str,
        user_access_token: str,
        timeout_seconds: float = 10.0,
        client: httpx.Client | None = None,
    ) -> None:
        base_url = supabase_url.strip().rstrip("/")
        if not base_url:
            raise ValueError("supabase_url boş olamaz.")
        if not publishable_key.strip():
            raise ValueError("publishable_key boş olamaz.")
        if not user_access_token.strip():
            raise ValueError("user_access_token boş olamaz.")

        self._rest_base = f"{base_url}/rest/v1"
        self._headers = {
            "apikey": publishable_key.strip(),
            "Authorization": f"Bearer {user_access_token.strip()}",
            "Content-Type": "application/json",
            "Prefer": "return=representation",
        }
        self._categories_cache_lock = threading.Lock()
        self._categories_cache: dict[UUID, list[CategoryRecord]] = {}
        self._uses_pooled_client = client is None
        self._client = (
            client
            if client is not None
            else _get_pooled_httpx_client(base_url, float(timeout_seconds))
        )

    def close(self) -> None:
        """İstek kapsamlı önbelleği temizler; havuzdaki veya enjekte istemciyi kapatmaz."""
        with self._categories_cache_lock:
            self._categories_cache.clear()

    def _request(
        self,
        method: str,
        table: str,
        *,
        params: dict[str, str] | list[tuple[str, str]] | None = None,
        json_body: Any = None,
        extra_headers: dict[str, str] | None = None,
    ) -> Any:
        url = f"{self._rest_base}/{table}"
        headers = dict(self._headers)
        if extra_headers:
            headers.update(extra_headers)
        query_params: httpx.QueryParams | None = None
        if params is not None:
            qp = httpx.QueryParams()
            items = params.items() if isinstance(params, dict) else params
            for key, value in items:
                qp = qp.add(key, value)
            query_params = qp
        try:
            response = self._client.request(
                method,
                url,
                params=query_params,
                json=json_body,
                headers=headers,
            )
        except httpx.HTTPError as exc:
            logger.warning("supabase_rest_network_error exc_type=%s", type(exc).__name__)
            raise RepositoryUnavailableError() from exc

        if response.status_code == status.HTTP_409_CONFLICT:
            raise RepositoryConflictError("Kayıt benzersizlik kısıtı nedeniyle oluşturulamadı.")

        if response.status_code in {
            status.HTTP_400_BAD_REQUEST,
            status.HTTP_422_UNPROCESSABLE_CONTENT,
        }:
            error_code = self._extract_pg_code(response)
            if error_code == "23505":
                raise RepositoryConflictError("Bu kayıt zaten mevcut.")
            raise RepositoryValidationError("Veritabanı kısıt doğrulaması başarısız oldu.")

        if response.status_code in {status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN}:
            logger.warning("supabase_rest_auth_rejected status=%s", response.status_code)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Veritabanı oturum yetkisi doğrulanamadı.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if response.status_code >= 500:
            logger.warning("supabase_rest_server_error status=%s", response.status_code)
            raise RepositoryUnavailableError()

        if response.status_code == status.HTTP_204_NO_CONTENT or not response.content:
            return None

        return response.json()

    @staticmethod
    def _extract_pg_code(response: httpx.Response) -> str | None:
        try:
            data = response.json()
        except ValueError:
            return None
        if isinstance(data, dict):
            code = data.get("code")
            if isinstance(code, str):
                return code
        return None

    @staticmethod
    def _extract_slug(row: dict[str, Any]) -> str | None:
        nested = row.get("categories")
        if isinstance(nested, dict):
            slug = nested.get("slug")
            if isinstance(slug, str):
                return slug
        raw = row.get("category_slug")
        return raw if isinstance(raw, str) else None

    def _to_transaction_record(self, row: dict[str, Any]) -> TransactionRecord:
        return TransactionRecord(
            id=UUID(str(row["id"])),
            category_slug=self._extract_slug(row),
            category_id=UUID(str(row["category_id"])) if row.get("category_id") else None,
            type=row["type"],
            description=str(row["description"]),
            amount_minor=int(row["amount_minor"]),
            currency=row["currency"],
            occurred_at=_date_only(row["occurred_at"]) or "",
            is_approximate=bool(row.get("is_approximate", False)),
            source=row.get("source") or "manual",
            created_at=str(row["created_at"]),
        )

    def _to_budget_record(self, row: dict[str, Any]) -> BudgetRecord:
        return BudgetRecord(
            id=UUID(str(row["id"])),
            category_slug=self._extract_slug(row),
            category_id=UUID(str(row["category_id"])) if row.get("category_id") else None,
            period_year=int(row["period_year"]),
            period_month=int(row["period_month"]),
            limit_minor=int(row["limit_minor"]),
            currency=row["currency"],
        )

    def _to_goal_record(self, row: dict[str, Any]) -> SavingsGoalRecord:
        return SavingsGoalRecord(
            id=UUID(str(row["id"])),
            title=str(row["title"]),
            target_minor=int(row["target_minor"]),
            current_minor=int(row["current_minor"]),
            currency=row["currency"],
            target_date=_date_only(row.get("target_date")),
            status=row.get("status") or "active",
        )

    def list_categories(self, user_id: UUID) -> list[CategoryRecord]:
        with self._categories_cache_lock:
            cached = self._categories_cache.get(user_id)
            if cached is not None:
                return list(cached)
        data = self._request(
            "GET",
            "categories",
            params={
                "select": "id,slug,name,kind,is_system,is_essential,color_token",
                "order": "is_system.desc,slug.asc",
            },
        )
        categories = [CategoryRecord.model_validate(item) for item in (data or [])]
        with self._categories_cache_lock:
            self._categories_cache[user_id] = categories
        return list(categories)

    def resolve_category(
        self,
        user_id: UUID,
        *,
        category_id: UUID | None = None,
        category_slug: str | None = None,
    ) -> CategoryRecord | None:
        if category_id is None and category_slug is None:
            return None
        categories = self.list_categories(user_id)
        if category_id is not None:
            for cat in categories:
                if cat.id == category_id:
                    return cat
            return None
        # Kullanıcı kategorisi (is_system=False), aynı slug'daki sistem kategorisinden önceliklidir.
        system_match: CategoryRecord | None = None
        for cat in categories:
            if cat.slug == category_slug:
                if not cat.is_system:
                    return cat
                if system_match is None:
                    system_match = cat
        return system_match

    def list_transactions(
        self,
        user_id: UUID,
        *,
        currency: CurrencyCode | None = None,
        tx_type: TransactionType | None = None,
        category_slug: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[TransactionRecord]:
        params: list[tuple[str, str]] = [
            ("select", "*,categories(slug)"),
            ("user_id", f"eq.{user_id}"),
            ("order", "occurred_at.desc,created_at.desc"),
            ("limit", str(limit)),
            ("offset", str(offset)),
        ]
        if currency is not None:
            params.append(("currency", f"eq.{currency}"))
        if tx_type is not None:
            params.append(("type", f"eq.{tx_type}"))
        if category_slug is not None:
            cat = self.resolve_category(user_id, category_slug=category_slug)
            if cat is None:
                return []
            params.append(("category_id", f"eq.{cat.id}"))
        if date_from is not None:
            params.append(("occurred_at", f"gte.{date_from.isoformat()}T00:00:00+00:00"))
        if date_to is not None:
            params.append(("occurred_at", f"lte.{date_to.isoformat()}T23:59:59.999999+00:00"))
        data = self._request("GET", "transactions", params=params)
        return [self._to_transaction_record(item) for item in (data or [])]

    def get_transaction(self, user_id: UUID, transaction_id: UUID) -> TransactionRecord | None:
        data = self._request(
            "GET",
            "transactions",
            params={
                "select": "*,categories(slug)",
                "id": f"eq.{transaction_id}",
                "user_id": f"eq.{user_id}",
                "limit": "1",
            },
        )
        return self._to_transaction_record(data[0]) if data else None

    def list_transaction_hashes(self, user_id: UUID) -> set[str]:
        data = self._request(
            "GET",
            "transactions",
            params={
                "select": "external_hash",
                "user_id": f"eq.{user_id}",
                "external_hash": "not.is.null",
            },
        )
        return {
            str(item["external_hash"])
            for item in (data or [])
            if isinstance(item, dict) and item.get("external_hash")
        }

    def create_transaction(self, user_id: UUID, payload: TransactionCreate) -> TransactionRecord:
        cat_id: str | None = None
        if payload.category_id is not None or payload.category_slug is not None:
            cat = self.resolve_category(
                user_id,
                category_id=payload.category_id,
                category_slug=payload.category_slug,
            )
            if cat is None and payload.category_id is not None:
                raise RepositoryValidationError("Belirtilen kategori bulunamadı.")
            cat_id = str(cat.id) if cat is not None else None

        body: dict[str, Any] = {
            "user_id": str(user_id),
            "category_id": cat_id,
            "type": payload.type,
            "description": payload.description,
            "amount_minor": payload.amount_minor,
            "currency": payload.currency,
            "occurred_at": f"{payload.occurred_at.isoformat()}T00:00:00+00:00",
            "is_approximate": payload.is_approximate,
            "source": payload.source,
            "external_hash": payload.external_hash,
        }
        data = self._request(
            "POST",
            "transactions",
            params={"select": "*,categories(slug)"},
            json_body=body,
        )
        return self._to_transaction_record(data[0])

    def update_transaction(
        self, user_id: UUID, transaction_id: UUID, payload: TransactionUpdate
    ) -> TransactionRecord | None:
        updates = payload.model_dump(exclude_unset=True)
        body: dict[str, Any] = {}
        if "category_id" in updates or "category_slug" in updates:
            new_cat_id = updates.get("category_id")
            new_cat_slug = updates.get("category_slug")
            if new_cat_id is None and new_cat_slug is None:
                body["category_id"] = None
            else:
                cat = self.resolve_category(
                    user_id, category_id=new_cat_id, category_slug=new_cat_slug
                )
                if cat is None and new_cat_id is not None:
                    raise RepositoryValidationError("Belirtilen kategori bulunamadı.")
                body["category_id"] = str(cat.id) if cat is not None else None
        for field in ("type", "description", "amount_minor", "currency", "is_approximate"):
            if field in updates and updates[field] is not None:
                body[field] = updates[field]
        if "occurred_at" in updates and updates["occurred_at"] is not None:
            body["occurred_at"] = f"{updates['occurred_at'].isoformat()}T00:00:00+00:00"
        if not body:
            return self.get_transaction(user_id, transaction_id)
        data = self._request(
            "PATCH",
            "transactions",
            params={
                "select": "*,categories(slug)",
                "id": f"eq.{transaction_id}",
                "user_id": f"eq.{user_id}",
            },
            json_body=body,
        )
        return self._to_transaction_record(data[0]) if data else None

    def delete_transaction(self, user_id: UUID, transaction_id: UUID) -> bool:
        data = self._request(
            "DELETE",
            "transactions",
            params={"id": f"eq.{transaction_id}", "user_id": f"eq.{user_id}"},
        )
        return bool(data)

    def list_budgets(
        self,
        user_id: UUID,
        *,
        period_year: int | None = None,
        period_month: int | None = None,
        currency: CurrencyCode | None = None,
    ) -> list[BudgetRecord]:
        params: list[tuple[str, str]] = [
            ("select", "*,categories(slug)"),
            ("user_id", f"eq.{user_id}"),
            ("order", "period_year.desc,period_month.desc"),
        ]
        if period_year is not None:
            params.append(("period_year", f"eq.{period_year}"))
        if period_month is not None:
            params.append(("period_month", f"eq.{period_month}"))
        if currency is not None:
            params.append(("currency", f"eq.{currency}"))
        data = self._request("GET", "budgets", params=params)
        return [self._to_budget_record(item) for item in (data or [])]

    def get_budget(self, user_id: UUID, budget_id: UUID) -> BudgetRecord | None:
        data = self._request(
            "GET",
            "budgets",
            params={
                "select": "*,categories(slug)",
                "id": f"eq.{budget_id}",
                "user_id": f"eq.{user_id}",
                "limit": "1",
            },
        )
        return self._to_budget_record(data[0]) if data else None

    def create_budget(self, user_id: UUID, payload: BudgetCreate) -> BudgetRecord:
        cat_id: str | None = None
        if payload.category_id is not None or payload.category_slug is not None:
            cat = self.resolve_category(
                user_id,
                category_id=payload.category_id,
                category_slug=payload.category_slug,
            )
            if cat is None and payload.category_id is not None:
                raise RepositoryValidationError("Belirtilen kategori bulunamadı.")
            cat_id = str(cat.id) if cat is not None else None
        body = {
            "user_id": str(user_id),
            "category_id": cat_id,
            "period_year": payload.period_year,
            "period_month": payload.period_month,
            "limit_minor": payload.limit_minor,
            "currency": payload.currency,
        }
        data = self._request(
            "POST",
            "budgets",
            params={"select": "*,categories(slug)"},
            json_body=body,
        )
        return self._to_budget_record(data[0])

    def update_budget(
        self, user_id: UUID, budget_id: UUID, payload: BudgetUpdate
    ) -> BudgetRecord | None:
        body = payload.model_dump(exclude_unset=True, exclude_none=True)
        if not body:
            return self.get_budget(user_id, budget_id)
        data = self._request(
            "PATCH",
            "budgets",
            params={
                "select": "*,categories(slug)",
                "id": f"eq.{budget_id}",
                "user_id": f"eq.{user_id}",
            },
            json_body=body,
        )
        return self._to_budget_record(data[0]) if data else None

    def delete_budget(self, user_id: UUID, budget_id: UUID) -> bool:
        data = self._request(
            "DELETE",
            "budgets",
            params={"id": f"eq.{budget_id}", "user_id": f"eq.{user_id}"},
        )
        return bool(data)

    def list_goals(
        self, user_id: UUID, *, currency: CurrencyCode | None = None
    ) -> list[SavingsGoalRecord]:
        params: list[tuple[str, str]] = [
            ("select", "*"),
            ("user_id", f"eq.{user_id}"),
            ("order", "status.asc,target_date.asc.nullslast"),
        ]
        if currency is not None:
            params.append(("currency", f"eq.{currency}"))
        data = self._request("GET", "savings_goals", params=params)
        return [self._to_goal_record(item) for item in (data or [])]

    def get_goal(self, user_id: UUID, goal_id: UUID) -> SavingsGoalRecord | None:
        data = self._request(
            "GET",
            "savings_goals",
            params={"select": "*", "id": f"eq.{goal_id}", "user_id": f"eq.{user_id}", "limit": "1"},
        )
        return self._to_goal_record(data[0]) if data else None

    def create_goal(self, user_id: UUID, payload: SavingsGoalCreate) -> SavingsGoalRecord:
        body = {
            "user_id": str(user_id),
            "title": payload.title,
            "target_minor": payload.target_minor,
            "current_minor": payload.current_minor,
            "currency": payload.currency,
            "target_date": payload.target_date.isoformat() if payload.target_date else None,
            "status": payload.status,
        }
        data = self._request("POST", "savings_goals", json_body=body)
        return self._to_goal_record(data[0])

    def update_goal(
        self, user_id: UUID, goal_id: UUID, payload: SavingsGoalUpdate
    ) -> SavingsGoalRecord | None:
        updates = payload.model_dump(exclude_unset=True)
        body: dict[str, Any] = {}
        for field in ("title", "target_minor", "current_minor", "currency", "status"):
            if field in updates and updates[field] is not None:
                body[field] = updates[field]
        if "target_date" in updates:
            td = updates["target_date"]
            body["target_date"] = td.isoformat() if td is not None else None
        if not body:
            return self.get_goal(user_id, goal_id)
        data = self._request(
            "PATCH",
            "savings_goals",
            params={"id": f"eq.{goal_id}", "user_id": f"eq.{user_id}"},
            json_body=body,
        )
        return self._to_goal_record(data[0]) if data else None

    def delete_goal(self, user_id: UUID, goal_id: UUID) -> bool:
        data = self._request(
            "DELETE",
            "savings_goals",
            params={"id": f"eq.{goal_id}", "user_id": f"eq.{user_id}"},
        )
        return bool(data)

    def _assemble_job(self, user_id: UUID, job_row: dict[str, Any]) -> AnalysisJobDTO:
        job_id = str(job_row["id"])
        res_data = self._request(
            "GET",
            "analysis_results",
            params={"job_id": f"eq.{job_id}", "user_id": f"eq.{user_id}", "limit": "1"},
        )
        rec_data = self._request(
            "GET",
            "recommendations",
            params={"job_id": f"eq.{job_id}", "user_id": f"eq.{user_id}", "order": "priority.asc"},
        )
        run_data = self._request(
            "GET",
            "agent_runs",
            params={
                "job_id": f"eq.{job_id}",
                "user_id": f"eq.{user_id}",
                "order": "created_at.asc",
            },
        )
        return _build_analysis_job_dto(
            job_row,
            res_data[0] if res_data else None,
            rec_data or [],
            run_data or [],
        )

    def create_analysis_job(
        self,
        user_id: UUID,
        *,
        status: AnalysisJobStatus,
        input_type: AnalysisInputType,
        currency: CurrencyCode,
        period_start: date | None = None,
        period_end: date | None = None,
        idempotency_key: str | None = None,
        workflow_run_id: str | None = None,
        error_code: str | None = None,
        job_id: UUID | None = None,
    ) -> AnalysisJobDTO:
        resolved_id = job_id or uuid4()
        body: dict[str, Any] = {
            "id": str(resolved_id),
            "user_id": str(user_id),
            "status": status,
            "input_type": input_type,
            "period_start": period_start.isoformat() if period_start else None,
            "period_end": period_end.isoformat() if period_end else None,
            "currency": currency,
            "idempotency_key": idempotency_key,
            "workflow_run_id": workflow_run_id or str(resolved_id),
            "error_code": error_code,
            "started_at": _now_iso(),
        }
        data = self._request("POST", "analysis_jobs", json_body=body)
        return _build_analysis_job_dto(data[0], None, [], [])

    def get_analysis_job_by_idempotency(
        self, user_id: UUID, idempotency_key: str
    ) -> AnalysisJobDTO | None:
        data = self._request(
            "GET",
            "analysis_jobs",
            params={
                "user_id": f"eq.{user_id}",
                "idempotency_key": f"eq.{idempotency_key}",
                "limit": "1",
            },
        )
        return self._assemble_job(user_id, data[0]) if data else None

    def update_analysis_job(
        self,
        user_id: UUID,
        job_id: UUID,
        *,
        status: AnalysisJobStatus,
        currency: CurrencyCode | None = None,
        error_code: str | None = None,
        completed: bool = False,
    ) -> AnalysisJobDTO | None:
        body: dict[str, Any] = {"status": status, "error_code": error_code}
        if currency is not None:
            body["currency"] = currency
        if completed:
            body["completed_at"] = _now_iso()
        data = self._request(
            "PATCH",
            "analysis_jobs",
            params={"id": f"eq.{job_id}", "user_id": f"eq.{user_id}"},
            json_body=body,
        )
        return self._assemble_job(user_id, data[0]) if data else None

    def list_analysis_jobs(
        self, user_id: UUID, *, limit: int = 50, offset: int = 0
    ) -> list[AnalysisJobDTO]:
        data = self._request(
            "GET",
            "analysis_jobs",
            params={
                "user_id": f"eq.{user_id}",
                "order": "created_at.desc",
                "limit": str(limit),
                "offset": str(offset),
            },
        )
        return [self._assemble_job(user_id, row) for row in (data or [])]

    def get_analysis_job(self, user_id: UUID, job_id: UUID) -> AnalysisJobDTO | None:
        data = self._request(
            "GET",
            "analysis_jobs",
            params={"id": f"eq.{job_id}", "user_id": f"eq.{user_id}", "limit": "1"},
        )
        return self._assemble_job(user_id, data[0]) if data else None

    def save_analysis_result(
        self,
        user_id: UUID,
        job_id: UUID,
        *,
        summary_json: dict[str, Any],
        metrics_json: dict[str, Any],
        insights_json: list[dict[str, Any]],
        risks_json: list[dict[str, Any]],
        critic_status: CriticDecision | None,
        needs_user_review: bool,
        disclaimer: str,
    ) -> None:
        body = {
            "job_id": str(job_id),
            "user_id": str(user_id),
            "summary_json": summary_json,
            "metrics_json": metrics_json,
            "insights_json": insights_json,
            "risks_json": risks_json,
            "critic_status": critic_status,
            "needs_user_review": needs_user_review,
            "disclaimer": disclaimer,
        }
        self._request(
            "POST",
            "analysis_results",
            params={"on_conflict": "job_id"},
            json_body=body,
            extra_headers={"Prefer": "resolution=merge-duplicates,return=representation"},
        )

    def replace_job_recommendations(
        self,
        user_id: UUID,
        job_id: UUID,
        recommendations: Sequence[RecommendationDTO],
    ) -> list[RecommendationDTO]:
        self._request(
            "DELETE",
            "recommendations",
            params={"job_id": f"eq.{job_id}", "user_id": f"eq.{user_id}"},
        )
        if not recommendations:
            return []
        payload = [
            {
                "job_id": str(job_id),
                "user_id": str(user_id),
                "title": item.title,
                "rationale": item.rationale,
                "action": item.action,
                "estimated_impact_minor": item.estimated_impact_minor,
                "difficulty": item.difficulty,
                "priority": item.priority,
                "target_date": item.target_date,
                "user_status": item.user_status,
            }
            for item in recommendations
        ]
        data = self._request("POST", "recommendations", json_body=payload)
        return [
            RecommendationDTO(
                id=UUID(str(row["id"])),
                title=str(row["title"]),
                rationale=str(row["rationale"]),
                action=str(row["action"]),
                estimated_impact_minor=(
                    int(row["estimated_impact_minor"])
                    if row.get("estimated_impact_minor") is not None
                    else None
                ),
                difficulty=row.get("difficulty") or "medium",
                priority=int(row.get("priority", 3)),
                target_date=_date_only(row.get("target_date")),
                user_status=row.get("user_status") or "pending",
            )
            for row in (data or [])
        ]

    def update_recommendation_status(
        self, user_id: UUID, rec_id: UUID, user_status: RecommendationStatus
    ) -> RecommendationDTO | None:
        data = self._request(
            "PATCH",
            "recommendations",
            params={"id": f"eq.{rec_id}", "user_id": f"eq.{user_id}"},
            json_body={"user_status": user_status},
        )
        if not data:
            return None
        row = data[0]
        return RecommendationDTO(
            id=UUID(str(row["id"])),
            title=str(row["title"]),
            rationale=str(row["rationale"]),
            action=str(row["action"]),
            estimated_impact_minor=(
                int(row["estimated_impact_minor"])
                if row.get("estimated_impact_minor") is not None
                else None
            ),
            difficulty=row.get("difficulty") or "medium",
            priority=int(row.get("priority", 3)),
            target_date=_date_only(row.get("target_date")),
            user_status=row.get("user_status") or "pending",
        )

    def save_agent_runs(
        self,
        user_id: UUID,
        job_id: UUID,
        traces: Sequence[AgentTraceDTO],
        input_hashes: Sequence[str] | None = None,
    ) -> None:
        if not traces:
            return
        payload = [
            {
                "job_id": str(job_id),
                "user_id": str(user_id),
                "agent_name": trace.agent_name,
                "model_provider": trace.model_provider,
                "model_id": trace.model_id,
                "status": trace.status,
                "input_hash": (
                    input_hashes[idx]
                    if input_hashes is not None and idx < len(input_hashes)
                    else None
                ),
                "latency_ms": trace.latency_ms,
                "token_usage": {
                    "input_tokens": trace.input_tokens,
                    "output_tokens": trace.output_tokens,
                },
                "estimated_cost": trace.estimated_cost_usd,
            }
            for idx, trace in enumerate(traces)
        ]
        self._request("POST", "agent_runs", json_body=payload)

    def create_import_record(
        self,
        user_id: UUID,
        *,
        filename: str,
        total_rows: int,
        imported_rows: int,
        duplicate_rows: int,
        invalid_rows: int,
        status: str = "previewed",
        import_id: UUID | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "user_id": str(user_id),
            "filename": filename,
            "total_rows": total_rows,
            "imported_rows": imported_rows,
            "duplicate_rows": duplicate_rows,
            "invalid_rows": invalid_rows,
            "status": status,
        }
        if import_id is not None:
            body["id"] = str(import_id)
        data = self._request("POST", "imports", json_body=body)
        return dict(data[0])

    def get_import_record(self, user_id: UUID, import_id: UUID) -> dict[str, Any] | None:
        data = self._request(
            "GET",
            "imports",
            params={"id": f"eq.{import_id}", "user_id": f"eq.{user_id}", "limit": "1"},
        )
        return dict(data[0]) if data else None

    def update_import_record(
        self,
        user_id: UUID,
        import_id: UUID,
        *,
        status: str,
        imported_rows: int | None = None,
        duplicate_rows: int | None = None,
        invalid_rows: int | None = None,
    ) -> dict[str, Any] | None:
        body: dict[str, Any] = {"status": status}
        if imported_rows is not None:
            body["imported_rows"] = imported_rows
        if duplicate_rows is not None:
            body["duplicate_rows"] = duplicate_rows
        if invalid_rows is not None:
            body["invalid_rows"] = invalid_rows
        data = self._request(
            "PATCH",
            "imports",
            params={"id": f"eq.{import_id}", "user_id": f"eq.{user_id}"},
            json_body=body,
        )
        return dict(data[0]) if data else None

    @staticmethod
    def _to_report_record(row: dict[str, Any]) -> ReportRecordDTO:
        return ReportRecordDTO(
            id=UUID(str(row["id"])),
            job_id=UUID(str(row["job_id"])) if row.get("job_id") else None,
            title=str(row["title"]),
            period_start=_date_only(row.get("period_start")),
            period_end=_date_only(row.get("period_end")),
            currency=row["currency"],
            created_at=str(row["created_at"]),
        )

    def list_reports(self, user_id: UUID) -> list[ReportRecordDTO]:
        data = self._request(
            "GET",
            "reports",
            params={
                "select": "id,job_id,title,period_start,period_end,currency,created_at",
                "user_id": f"eq.{user_id}",
                "order": "created_at.desc",
            },
        )
        return [self._to_report_record(item) for item in (data or [])]

    def get_report_with_snapshot(
        self, user_id: UUID, report_id: UUID
    ) -> tuple[ReportRecordDTO, dict[str, Any]] | None:
        data = self._request(
            "GET",
            "reports",
            params={"id": f"eq.{report_id}", "user_id": f"eq.{user_id}", "limit": "1"},
        )
        if not data:
            return None
        row = data[0]
        snapshot = row.get("snapshot_json")
        return self._to_report_record(row), snapshot if isinstance(snapshot, dict) else {}

    def create_report(
        self,
        user_id: UUID,
        *,
        title: str,
        job_id: UUID | None,
        period_start: date | None,
        period_end: date | None,
        currency: CurrencyCode,
        snapshot_json: dict[str, Any],
    ) -> ReportRecordDTO:
        body = {
            "user_id": str(user_id),
            "job_id": str(job_id) if job_id else None,
            "title": title,
            "period_start": period_start.isoformat() if period_start else None,
            "period_end": period_end.isoformat() if period_end else None,
            "currency": currency,
            "snapshot_json": snapshot_json,
        }
        data = self._request(
            "POST",
            "reports",
            params={"select": "id,job_id,title,period_start,period_end,currency,created_at"},
            json_body=body,
        )
        return self._to_report_record(data[0])

    def delete_report(self, user_id: UUID, report_id: UUID) -> bool:
        data = self._request(
            "DELETE",
            "reports",
            params={"id": f"eq.{report_id}", "user_id": f"eq.{user_id}"},
        )
        return bool(data)

    def list_consents(self, user_id: UUID) -> list[UserConsentRecord]:
        data = self._request(
            "GET",
            "user_consents",
            params={"user_id": f"eq.{user_id}", "order": "accepted_at.desc"},
        )
        return [UserConsentRecord.model_validate(item) for item in (data or [])]

    def create_consent(self, user_id: UUID, payload: UserConsentCreate) -> UserConsentRecord:
        body = {
            "user_id": str(user_id),
            "consent_type": payload.consent_type,
            "version": payload.version,
            "accepted": payload.accepted,
        }
        data = self._request("POST", "user_consents", json_body=body)
        return UserConsentRecord.model_validate(data[0])

    def create_audit_event(
        self,
        user_id: UUID,
        *,
        event_type: str,
        resource_type: str | None = None,
        resource_id: str | None = None,
        metadata_json: dict[str, Any] | None = None,
    ) -> AuditEventRecord:
        body = {
            "user_id": str(user_id),
            "event_type": event_type,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "metadata_json": metadata_json or {},
        }
        data = self._request("POST", "audit_events", json_body=body)
        return AuditEventRecord.model_validate(data[0])

    def list_audit_events(self, user_id: UUID, *, limit: int = 100) -> list[AuditEventRecord]:
        data = self._request(
            "GET",
            "audit_events",
            params={
                "user_id": f"eq.{user_id}",
                "order": "created_at.desc",
                "limit": str(limit),
            },
        )
        return [AuditEventRecord.model_validate(item) for item in (data or [])]

    def export_user_data(self, user_id: UUID) -> dict[str, Any]:
        return {
            "categories": [
                cat.model_dump(mode="json")
                for cat in self.list_categories(user_id)
                if not cat.is_system
            ],
            "transactions": [
                tx.model_dump(mode="json") for tx in self.list_transactions(user_id, limit=10000)
            ],
            "budgets": [b.model_dump(mode="json") for b in self.list_budgets(user_id)],
            "savings_goals": [g.model_dump(mode="json") for g in self.list_goals(user_id)],
            "analysis_jobs": [
                j.model_dump(mode="json") for j in self.list_analysis_jobs(user_id, limit=1000)
            ],
            "imports": self._request(
                "GET", "imports", params={"user_id": f"eq.{user_id}", "order": "created_at.desc"}
            )
            or [],
            "reports": [r.model_dump(mode="json") for r in self.list_reports(user_id)],
            "user_consents": [c.model_dump(mode="json") for c in self.list_consents(user_id)],
            "audit_events": [
                e.model_dump(mode="json") for e in self.list_audit_events(user_id, limit=1000)
            ],
        }


def get_repository(
    settings: Annotated[Settings, Depends(get_settings)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
) -> Generator[FinanceRepository, None, None]:
    """Supabase RLS uyumlu repository bağımlılığı (testlerde override edilebilir)."""
    if (
        settings.supabase_url is None
        or not settings.supabase_url.strip()
        or settings.supabase_publishable_key is None
        or not settings.supabase_publishable_key.strip()
    ):
        raise RepositoryNotConfiguredError()

    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials.strip()
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Kimlik doğrulama gerekli.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    repo = SupabaseRestRepository(
        supabase_url=settings.supabase_url,
        publishable_key=settings.supabase_publishable_key,
        user_access_token=credentials.credentials,
    )
    try:
        yield repo
    finally:
        repo.close()
