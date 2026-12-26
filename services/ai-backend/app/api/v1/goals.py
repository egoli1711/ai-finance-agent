"""Tasarruf hedefleri CRUD uç noktaları."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from app.api.v1._deps import CurrentUserDep, RepoDep, raise_from_repo_error, raise_not_found
from app.repositories.store import RepositoryConflictError, RepositoryValidationError
from app.schemas.common import CurrencyCode
from app.schemas.finance import SavingsGoalCreate, SavingsGoalRecord, SavingsGoalUpdate

router = APIRouter()


@router.get("", response_model=list[SavingsGoalRecord], summary="Tasarruf hedeflerini listeler")
def list_goals(
    current_user: CurrentUserDep,
    repo: RepoDep,
    currency: Annotated[CurrencyCode | None, Query()] = None,
) -> list[SavingsGoalRecord]:
    """Doğrulanmış kullanıcıya ait tasarruf hedeflerini döndürür."""
    return repo.list_goals(current_user.user_id, currency=currency)


@router.post(
    "",
    response_model=SavingsGoalRecord,
    status_code=status.HTTP_201_CREATED,
    summary="Yeni tasarruf hedefi oluşturur",
)
def create_goal(
    payload: SavingsGoalCreate,
    current_user: CurrentUserDep,
    repo: RepoDep,
) -> SavingsGoalRecord:
    """Yeni tasarruf hedefi kaydeder."""
    try:
        return repo.create_goal(current_user.user_id, payload)
    except (RepositoryConflictError, RepositoryValidationError) as exc:
        raise_from_repo_error(exc)


@router.patch(
    "/{goal_id}",
    response_model=SavingsGoalRecord,
    summary="Tasarruf hedefini günceller",
)
def update_goal(
    goal_id: UUID,
    payload: SavingsGoalUpdate,
    current_user: CurrentUserDep,
    repo: RepoDep,
) -> SavingsGoalRecord:
    """Yalnızca aktif kullanıcıya ait tasarruf hedefini günceller; aksi durumda 404 döndürür."""
    try:
        updated = repo.update_goal(current_user.user_id, goal_id, payload)
    except (RepositoryConflictError, RepositoryValidationError) as exc:
        raise_from_repo_error(exc)
    if updated is None:
        raise_not_found("Tasarruf hedefi bulunamadı.")
    return updated


@router.delete(
    "/{goal_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Tasarruf hedefini siler",
)
def delete_goal(
    goal_id: UUID,
    current_user: CurrentUserDep,
    repo: RepoDep,
) -> Response:
    """Yalnızca aktif kullanıcıya ait tasarruf hedefini siler; aksi durumda 404 döndürür."""
    deleted = repo.delete_goal(current_user.user_id, goal_id)
    if not deleted:
        raise_not_found("Tasarruf hedefi bulunamadı.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
