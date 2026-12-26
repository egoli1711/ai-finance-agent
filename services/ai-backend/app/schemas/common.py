"""`@ai-finance/shared-contracts` ile uyumlu ortak Pydantic v2 modelleri."""

from typing import Literal

from pydantic import BaseModel, Field

CurrencyCode = Literal["TRY", "USD", "EUR", "GBP"]


class ErrorDetail(BaseModel):
    """Yapılandırılmış API hata zarfındaki tekil alan veya bağlam detayı."""

    message: str
    field: str | None = None
    code: str | None = None


class ErrorBody(BaseModel):
    """Standart hata gövdesi."""

    code: str
    message: str
    request_id: str
    details: list[ErrorDetail] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    """Standart API hata yanıt zarfı."""

    error: ErrorBody


class HealthResponse(BaseModel):
    """Servis sağlık kontrolü yanıt modeli."""

    status: Literal["ok", "degraded"]
    service: str
    version: str
    environment: str
    timestamp: str
