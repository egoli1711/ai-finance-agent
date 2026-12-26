"""KVKK onay tarihçesi, JSON veri dışa aktarımı ve hesap silme talebi uç noktaları."""

from datetime import UTC, datetime

from fastapi import APIRouter, status

from app.api.v1._deps import CurrentUserDep, RepoDep
from app.schemas.account import (
    AccountDeleteRequest,
    AccountDeleteResponse,
    AccountExportResponse,
    UserConsentCreate,
    UserConsentRecord,
)

router = APIRouter()


@router.get(
    "/consents",
    response_model=list[UserConsentRecord],
    summary="Kullanıcı aydınlatma ve onay tarihçesini listeler",
)
def list_consents(current_user: CurrentUserDep, repo: RepoDep) -> list[UserConsentRecord]:
    """Doğrulanmış kullanıcıya ait append-only onay kayıtlarını döndürür."""
    return repo.list_consents(current_user.user_id)


@router.post(
    "/consents",
    response_model=UserConsentRecord,
    status_code=status.HTTP_201_CREATED,
    summary="Yeni kullanıcı onay/geri çekme kaydı ekler",
)
def create_consent(
    payload: UserConsentCreate,
    current_user: CurrentUserDep,
    repo: RepoDep,
) -> UserConsentRecord:
    """KVKK veya AI veri işleme onay tercihini yeni bir kayıt olarak ekler."""
    record = repo.create_consent(current_user.user_id, payload)
    repo.create_audit_event(
        current_user.user_id,
        event_type="consent_recorded",
        resource_type="user_consent",
        resource_id=str(record.id),
        metadata_json={
            "consent_type": record.consent_type,
            "version": record.version,
            "accepted": record.accepted,
        },
    )
    return record


@router.get(
    "/export",
    response_model=AccountExportResponse,
    summary="Kullanıcının tüm verilerini JSON olarak dışa aktarır",
)
def export_account_data(
    current_user: CurrentUserDep,
    repo: RepoDep,
) -> AccountExportResponse:
    """Doğrulanmış kullanıcıya ait tüm kayıtları taşınabilir JSON formatında döndürür."""
    data = repo.export_user_data(current_user.user_id)
    repo.create_audit_event(
        current_user.user_id,
        event_type="account_data_exported",
        resource_type="account",
        resource_id=str(current_user.user_id),
    )
    return AccountExportResponse(
        exported_at=datetime.now(UTC).isoformat(),
        user_id=current_user.user_id,
        data=data,
    )


@router.post(
    "/delete-request",
    response_model=AccountDeleteResponse,
    summary="Hesap ve veri silme talebi oluşturur",
)
def request_account_deletion(
    payload: AccountDeleteRequest,
    current_user: CurrentUserDep,
    repo: RepoDep,
) -> AccountDeleteResponse:
    """Hesap silme talebini `audit_events` tablosuna kaydeder ve prosedürü açıklar."""
    event = repo.create_audit_event(
        current_user.user_id,
        event_type="account_deletion_requested",
        resource_type="account",
        resource_id=str(current_user.user_id),
        metadata_json={
            "confirmation": payload.confirmation,
            "has_reason": bool(payload.reason and payload.reason.strip()),
        },
    )
    return AccountDeleteResponse(
        request_recorded=True,
        audit_event_id=event.id,
        status="pending_verification",
        message_tr=(
            "Hesap silme talebiniz denetim izine kaydedildi. Güvenlik gereği otomatik silme "
            "yapılmaz; kimlik doğrulaması sonrası tüm kullanıcı verileri kalıcı olarak temizlenir."
        ),
        procedure_steps_tr=[
            (
                "Önce /api/v1/account/export uç noktasından verilerinizin JSON yedeğini "
                "indirebilirsiniz."
            ),
            "Talebiniz yönetici/destek doğrulama kuyruğunda audit_event_id ile takip edilir.",
            (
                "Onay sonrası Supabase Auth kullanıcısı silindiğinde ON DELETE CASCADE ile "
                "ilişkili tüm tablolar temizlenir."
            ),
        ],
    )
