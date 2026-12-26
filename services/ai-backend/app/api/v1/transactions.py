"""Kullanıcı finansal işlem CRUD uç noktaları."""

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from app.api.v1._deps import CurrentUserDep, RepoDep, raise_from_repo_error, raise_not_found
from app.finance.models import TransactionType
from app.repositories.store import RepositoryConflictError, RepositoryValidationError
from app.schemas.common import CurrencyCode
from app.schemas.finance import TransactionCreate, TransactionRecord, TransactionUpdate
from app.security.sanitizer import neutralize_csv_cell

router = APIRouter()


@router.get("", response_model=list[TransactionRecord], summary="İşlemleri listeler")
def list_transactions(
    current_user: CurrentUserDep,
    repo: RepoDep,
    currency: Annotated[CurrencyCode | None, Query()] = None,
    tx_type: Annotated[TransactionType | None, Query(alias="type")] = None,
    category_slug: Annotated[str | None, Query()] = None,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[TransactionRecord]:
    """Doğrulanmış kullanıcıya ait işlemleri filtreleyerek döndürür."""
    return repo.list_transactions(
        current_user.user_id,
        currency=currency,
        tx_type=tx_type,
        category_slug=category_slug,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )


@router.post(
    "",
    response_model=TransactionRecord,
    status_code=status.HTTP_201_CREATED,
    summary="Yeni işlem oluşturur",
)
def create_transaction(
    payload: TransactionCreate,
    current_user: CurrentUserDep,
    repo: RepoDep,
) -> TransactionRecord:
    """Doğrulanmış kullanıcı adına yeni finansal işlem kaydeder."""
    safe_payload = payload.model_copy(
        update={"description": neutralize_csv_cell(payload.description)}
    )
    try:
        return repo.create_transaction(current_user.user_id, safe_payload)
    except (RepositoryConflictError, RepositoryValidationError) as exc:
        raise_from_repo_error(exc)


@router.patch(
    "/{transaction_id}",
    response_model=TransactionRecord,
    summary="Mevcut işlemi günceller",
)
def update_transaction(
    transaction_id: UUID,
    payload: TransactionUpdate,
    current_user: CurrentUserDep,
    repo: RepoDep,
) -> TransactionRecord:
    """Yalnızca aktif kullanıcıya ait işlemi günceller; aksi durumda 404 döndürür."""
    safe_payload = (
        payload.model_copy(update={"description": neutralize_csv_cell(payload.description)})
        if payload.description is not None
        else payload
    )
    try:
        updated = repo.update_transaction(current_user.user_id, transaction_id, safe_payload)
    except (RepositoryConflictError, RepositoryValidationError) as exc:
        raise_from_repo_error(exc)
    if updated is None:
        raise_not_found("İşlem bulunamadı.")
    return updated


@router.delete(
    "/{transaction_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Mevcut işlemi siler",
)
def delete_transaction(
    transaction_id: UUID,
    current_user: CurrentUserDep,
    repo: RepoDep,
) -> Response:
    """Yalnızca aktif kullanıcıya ait işlemi siler; aksi durumda 404 döndürür."""
    deleted = repo.delete_transaction(current_user.user_id, transaction_id)
    if not deleted:
        raise_not_found("İşlem bulunamadı.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
