"""FAZ 13: PDF rapor oluşturma, listeleme, indirme ve silme uç noktaları."""

from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Response, status

from app.api.v1._deps import CurrentUserDep, RepoDep, raise_from_repo_error, raise_not_found
from app.finance.engine import calculate_finance_metrics
from app.finance.models import FinanceTransactionInput
from app.prompts.base import DISCLAIMER_TR
from app.repositories.store import RepositoryConflictError, RepositoryValidationError
from app.schemas.reports import ReportCreateRequest, ReportRecordDTO
from app.services.pdf_report import generate_report_pdf

router = APIRouter()


@router.get("", response_model=list[ReportRecordDTO], summary="Raporları listeler")
def list_reports(current_user: CurrentUserDep, repo: RepoDep) -> list[ReportRecordDTO]:
    """Doğrulanmış kullanıcıya ait oluşturulmuş raporları listeler."""
    return repo.list_reports(current_user.user_id)


@router.post(
    "",
    response_model=ReportRecordDTO,
    status_code=status.HTTP_201_CREATED,
    summary="Yeni PDF rapor anlık görüntüsü oluşturur",
)
def create_report(
    payload: ReportCreateRequest,
    current_user: CurrentUserDep,
    repo: RepoDep,
) -> ReportRecordDTO:
    """Belirli bir analiz işinden veya dönem işlemlerinden değişmez rapor kaydı oluşturur."""
    period_start = payload.period_start
    period_end = payload.period_end
    currency = payload.currency
    snapshot: dict[str, Any]

    if payload.job_id is not None:
        job = repo.get_analysis_job(current_user.user_id, payload.job_id)
        if job is None:
            raise_not_found("İlişkili analiz işi bulunamadı.")
        currency = job.currency
        if period_start is None and job.period_start:
            period_start = date.fromisoformat(job.period_start)
        if period_end is None and job.period_end:
            period_end = date.fromisoformat(job.period_end)
        snapshot = {
            "summary": job.summary.model_dump(mode="json") if job.summary else None,
            "categories": [cat.model_dump(mode="json") for cat in job.categories],
            "risks": [r.model_dump(mode="json") for r in job.risks],
            "recommendations": [rec.model_dump(mode="json") for rec in job.recommendations],
            "report_summary": job.report_summary,
            "disclaimer": job.disclaimer or DISCLAIMER_TR,
        }
        default_title = f"Finansal Farkındalık Analiz Raporu ({currency})"
    else:
        transactions = repo.list_transactions(
            current_user.user_id,
            currency=currency,
            date_from=period_start,
            date_to=period_end,
            limit=5000,
        )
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
        ref_date = period_end or period_start or datetime.now(UTC).date()
        metrics = calculate_finance_metrics(
            tx_inputs,
            currency=currency,
            reference_date=ref_date,
        )
        metrics_json = metrics.model_dump(mode="json")
        snapshot = {
            "summary": {
                "total_income_minor": metrics_json["total_income_minor"],
                "total_expense_minor": metrics_json["total_expense_minor"],
                "total_debt_payment_minor": metrics_json["total_debt_payment_minor"],
                "total_saving_minor": metrics_json["total_saving_minor"],
                "net_cashflow_minor": metrics_json["net_cashflow_minor"],
                "savings_rate_percent": metrics_json["savings_rate_percent"],
                "debt_to_income_percent": metrics_json["debt_to_income_percent"],
            },
            "categories": metrics_json["category_totals"],
            "risks": [
                {
                    "code": sig["code"],
                    "severity": sig["severity"],
                    "evidence": sig["evidence_metric"],
                    "message_tr": sig["message_tr"],
                }
                for sig in metrics_json["risk_signals"]
            ],
            "recommendations": [],
            "report_summary": None,
            "disclaimer": DISCLAIMER_TR,
        }
        default_title = f"Dönem Finans Özeti Raporu ({currency})"

    title = payload.title or default_title
    try:
        report = repo.create_report(
            current_user.user_id,
            title=title,
            job_id=payload.job_id,
            period_start=period_start,
            period_end=period_end,
            currency=currency,
            snapshot_json=snapshot,
        )
    except (RepositoryConflictError, RepositoryValidationError) as exc:
        raise_from_repo_error(exc)

    repo.create_audit_event(
        current_user.user_id,
        event_type="report_created",
        resource_type="report",
        resource_id=str(report.id),
    )
    return report


@router.get("/{report_id}/download", summary="Raporu Türkçe Unicode PDF olarak indirir")
def download_report_pdf(
    report_id: UUID,
    current_user: CurrentUserDep,
    repo: RepoDep,
) -> Response:
    """Kayıtlı rapor anlık görüntüsünden PDF üretir ve ek olarak indirir."""
    found = repo.get_report_with_snapshot(current_user.user_id, report_id)
    if found is None:
        raise_not_found("Rapor bulunamadı.")
    record, snapshot = found

    period_start = date.fromisoformat(record.period_start) if record.period_start else None
    period_end = date.fromisoformat(record.period_end) if record.period_end else None

    pdf_bytes = generate_report_pdf(
        title=record.title,
        period_start=period_start,
        period_end=period_end,
        currency=record.currency,
        summary=snapshot.get("summary"),
        categories=snapshot.get("categories") or [],
        risks=snapshot.get("risks") or [],
        recommendations=snapshot.get("recommendations") or [],
        report_summary=snapshot.get("report_summary"),
        disclaimer=str(snapshot.get("disclaimer") or DISCLAIMER_TR),
    )
    filename = f"finans-raporu-{record.id}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.delete(
    "/{report_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Rapor kaydını siler",
)
def delete_report(
    report_id: UUID,
    current_user: CurrentUserDep,
    repo: RepoDep,
) -> Response:
    """Yalnızca aktif kullanıcıya ait raporu siler; aksi durumda 404 döndürür."""
    deleted = repo.delete_report(current_user.user_id, report_id)
    if not deleted:
        raise_not_found("Rapor bulunamadı.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
