"""KVKK onayları, denetim izi, veri dışa aktarma ve hesap silme talebi şemaları."""

from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class UserConsentCreate(BaseModel):
    """Append-only kullanıcı aydınlatma/onay kaydı oluşturma isteği."""

    model_config = ConfigDict(extra="forbid")

    consent_type: str = Field(min_length=1, max_length=80)
    version: str = Field(min_length=1, max_length=40)
    accepted: bool

    @field_validator("consent_type", "version")
    @classmethod
    def _strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Alan boş olamaz.")
        return cleaned


class UserConsentRecord(BaseModel):
    """Kullanıcı onay tarihçesi kaydı."""

    model_config = ConfigDict(extra="ignore")

    id: UUID
    consent_type: str
    version: str
    accepted: bool
    accepted_at: str
    created_at: str


class AuditEventRecord(BaseModel):
    """Append-only denetim izi kaydı."""

    model_config = ConfigDict(extra="ignore")

    id: UUID
    event_type: str
    resource_type: str | None = None
    resource_id: str | None = None
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class AccountExportResponse(BaseModel):
    """Kullanıcıya ait tüm verilerin taşınabilir JSON dışa aktarımı."""

    exported_at: str
    user_id: UUID
    data: dict[str, Any]


class AccountDeleteRequest(BaseModel):
    """Hesap ve veri silme talebi (otomatik silme yerine denetim izi kaydı oluşturur)."""

    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=400)
    confirmation: bool = True


class AccountDeleteResponse(BaseModel):
    """Hesap silme talebi yanıtı ve izlenecek prosedür açıklaması."""

    request_recorded: bool
    audit_event_id: UUID
    status: str
    message_tr: str
    procedure_steps_tr: list[str]
