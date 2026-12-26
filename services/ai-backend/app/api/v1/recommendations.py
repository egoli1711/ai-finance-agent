"""Tasarruf önerisi kullanıcı karar durumu güncelleme uç noktası."""

from uuid import UUID

from fastapi import APIRouter

from app.api.v1._deps import CurrentUserDep, RepoDep, raise_not_found
from app.schemas.analysis import RecommendationDTO, RecommendationUpdateRequest

router = APIRouter()


@router.patch(
    "/{rec_id}",
    response_model=RecommendationDTO,
    summary="Öneri karar durumunu günceller",
)
def update_recommendation(
    rec_id: UUID,
    payload: RecommendationUpdateRequest,
    current_user: CurrentUserDep,
    repo: RepoDep,
) -> RecommendationDTO:
    """Kullanıcının tasarruf önerisini kabul/red/erteleme kararını kaydeder."""
    updated = repo.update_recommendation_status(current_user.user_id, rec_id, payload.user_status)
    if updated is None:
        raise_not_found("Öneri kaydı bulunamadı.")
    repo.create_audit_event(
        current_user.user_id,
        event_type="recommendation_status_updated",
        resource_type="recommendation",
        resource_id=str(rec_id),
        metadata_json={"user_status": payload.user_status},
    )
    return updated
