"""Finans kategorileri listeleme uç noktası."""

from fastapi import APIRouter

from app.api.v1._deps import CurrentUserDep, RepoDep
from app.schemas.finance import CategoryRecord

router = APIRouter()


@router.get(
    "", response_model=list[CategoryRecord], summary="Kullanıcının erişebildiği kategoriler"
)
def list_categories(current_user: CurrentUserDep, repo: RepoDep) -> list[CategoryRecord]:
    """Sistem genelinde tanımlı ve kullanıcıya özel kategorileri döndürür."""
    return repo.list_categories(current_user.user_id)
