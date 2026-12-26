"""PDF rapor oluşturma ve listeleme için Pydantic v2 şemaları."""

from datetime import date
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.common import CurrencyCode


class ReportCreateRequest(BaseModel):
    """Yeni anlık görüntü (snapshot) PDF raporu oluşturma isteği."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=180)
    job_id: UUID | None = None
    period_start: date | None = None
    period_end: date | None = None
    currency: CurrencyCode = "TRY"

    @model_validator(mode="after")
    def _validate_period_order(self) -> "ReportCreateRequest":
        if (
            self.period_start is not None
            and self.period_end is not None
            and self.period_end < self.period_start
        ):
            raise ValueError("period_end, period_start tarihinden önce olamaz.")
        return self


class ReportRecordDTO(BaseModel):
    """Üretilmiş rapor meta veri kaydı."""

    model_config = ConfigDict(extra="ignore")

    id: UUID
    job_id: UUID | None = None
    title: str
    period_start: str | None = None
    period_end: str | None = None
    currency: CurrencyCode
    created_at: str
