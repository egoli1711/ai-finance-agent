"""Aylık bütçe limiti CRUD uç noktaları."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from app.api.v1._deps import CurrentUserDep, RepoDep, raise_from_repo_error, raise_not_found
from app.repositories.store import RepositoryConflictError, RepositoryValidationError
from app.schemas.common import CurrencyCode
from app.schemas.finance import BudgetCreate, BudgetRecord, BudgetUpdate

router = APIRouter()


@router.get("", response_model=list[BudgetRecord], summary="Bütçeleri listeler")
def list_budgets(
    current_user: CurrentUserDep,
    repo: RepoDep,
    year: Annotated[int | None, Query(ge=2000, le=2100)] = None,
    month: Annotated[int | None, Query(ge=1, le=12)] = None,
    currency: Annotated[CurrencyCode | None, Query()] = None,
) -> list[BudgetRecord]:
    """Doğrulanmış kullanıcıya ait aylık bütçe limitlerini listeler."""
    return repo.list_budgets(
        current_user.user_id,
        period_year=year,
        period_month=month,
        currency=currency,
    )


@router.post(
    "",
    response_model=BudgetRecord,
    status_code=status.HTTP_201_CREATED,
    summary="Yeni bütçe limiti oluşturur",
)
def create_budget(
    payload: BudgetCreate,
    current_user: CurrentUserDep,
    repo: RepoDep,
) -> BudgetRecord:
    """Yeni kategori veya genel aylık bütçe limiti kaydeder."""
    try:
        return repo.create_budget(current_user.user_id, payload)
    except (RepositoryConflictError, RepositoryValidationError) as exc:
        raise_from_repo_error(exc)


@router.patch("/{budget_id}", response_model=BudgetRecord, summary="Bütçe limitini günceller")
def update_budget(
    budget_id: UUID,
    payload: BudgetUpdate,
    current_user: CurrentUserDep,
    repo: RepoDep,
) -> BudgetRecord:
    """Yalnızca aktif kullanıcıya ait bütçe limitini günceller; aksi durumda 404 döndürür."""
    try:
        updated = repo.update_budget(current_user.user_id, budget_id, payload)
    except (RepositoryConflictError, RepositoryValidationError) as exc:
        raise_from_repo_error(exc)
    if updated is None:
        raise_not_found("Bütçe kaydı bulunamadı.")
    return updated


@router.delete(
    "/{budget_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Bütçe limitini siler",
)
def delete_budget(
    budget_id: UUID,
    current_user: CurrentUserDep,
    repo: RepoDep,
) -> Response:
    """Yalnızca aktif kullanıcıya ait bütçe limitini siler; aksi durumda 404 döndürür."""
    deleted = repo.delete_budget(current_user.user_id, budget_id)
    if not deleted:
        raise_not_found("Bütçe kaydı bulunamadı.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
