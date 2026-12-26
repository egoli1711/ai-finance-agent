"""CSV içe aktarma önizleme ve onaylama için Pydantic v2 şemaları."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator

from app.schemas.common import CurrencyCode
from app.schemas.finance import TransactionRecord, TransactionType


class CsvColumnMapping(BaseModel):
    """İsteğe bağlı CSV sütun adı eşleştirmesi."""

    model_config = ConfigDict(extra="forbid")

    date_col: str | None = Field(default=None, max_length=120)
    description_col: str | None = Field(default=None, max_length=120)
    amount_col: str | None = Field(default=None, max_length=120)
    currency_col: str | None = Field(default=None, max_length=120)
    type_col: str | None = Field(default=None, max_length=120)
    category_col: str | None = Field(default=None, max_length=120)


class CsvPreviewJsonRequest(BaseModel):
    """JSON gövdesi ile CSV önizleme isteği."""

    model_config = ConfigDict(extra="forbid")

    filename: str = Field(default="import.csv", min_length=1, max_length=255)
    content: str = Field(min_length=1)
    mapping: CsvColumnMapping | None = None
    default_currency: CurrencyCode = "TRY"
    default_type: TransactionType = "expense"

    @field_validator("filename")
    @classmethod
    def _strip_filename(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Dosya adı boş olamaz.")
        return cleaned


class CsvPreviewRowDTO(BaseModel):
    """Tekil CSV önizleme satırı."""

    row_number: int = Field(ge=1)
    occurred_at: str | None = None
    description: str
    amount_minor: int | None = None
    currency: CurrencyCode = "TRY"
    type: TransactionType = "expense"
    category_slug: str | None = None
    is_valid: bool
    is_duplicate: bool
    error_message: str | None = None
    external_hash: str | None = None
    formula_risk: bool = False


class CsvPreviewResponseDTO(BaseModel):
    """CSV önizleme özet yanıt modeli (henüz işlem kaydı yapılmamıştır)."""

    import_id: UUID
    filename: str
    total_rows: int
    valid_rows: int
    duplicate_rows: int
    invalid_rows: int
    rows: list[CsvPreviewRowDTO]


class CsvConfirmRowInput(BaseModel):
    """Stateless onaylama için opsiyonel satır verisi (sunucu tarafında tekrar doğrulanır)."""

    model_config = ConfigDict(extra="forbid")

    row_number: StrictInt = Field(ge=1)
    occurred_at: str
    description: str = Field(min_length=1, max_length=240)
    amount_minor: StrictInt = Field(ge=0)
    currency: CurrencyCode = "TRY"
    type: TransactionType = "expense"
    category_slug: str | None = None
    is_valid: bool = True
    is_duplicate: bool = False


class CsvConfirmRequest(BaseModel):
    """Önizlenmiş CSV satırlarından seçilen geçerli kayıtları onaylama isteği."""

    model_config = ConfigDict(extra="forbid")

    import_id: UUID
    selected_row_numbers: list[StrictInt] | None = None
    rows: list[CsvConfirmRowInput] | None = None


class CsvConfirmResponseDTO(BaseModel):
    """CSV onaylama sonuç özeti."""

    import_id: UUID
    status: str
    imported_rows: int
    skipped_duplicates: int
    skipped_invalid: int
    transactions: list[TransactionRecord]
