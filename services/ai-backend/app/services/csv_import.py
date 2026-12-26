"""FAZ 12: Güvenli CSV içe aktarma ayrıştırma, doğrulama, mükerrerlik ve önizleme servisi."""

import csv
import hashlib
import io
import threading
from collections import OrderedDict
from collections.abc import Sequence
from datetime import date, datetime
from uuid import UUID

from app.finance.engine import parse_tr_amount_to_minor
from app.finance.models import TransactionType
from app.prompts.base import SEEDED_CATEGORY_LABELS_TR, SEEDED_CATEGORY_SLUGS
from app.schemas.common import CurrencyCode
from app.schemas.imports import CsvColumnMapping, CsvPreviewRowDTO
from app.security.sanitizer import has_csv_formula_risk, neutralize_csv_cell

MAX_CSV_BYTES = 2 * 1024 * 1024  # 2 MB
MAX_CSV_ROWS = 2000

_SUPPORTED_DELIMITERS = (",", ";", "\t")
_TR_CASEFOLD_MAP = str.maketrans(
    {"İ": "i", "I": "ı", "Ğ": "ğ", "Ü": "ü", "Ş": "ş", "Ö": "ö", "Ç": "ç"}
)
_ASCII_TR_MAP = str.maketrans({"ğ": "g", "ü": "u", "ş": "s", "ı": "i", "ö": "o", "ç": "c"})

_DATE_ALIASES = frozenset(
    {"tarih", "date", "islem_tarihi", "islem tarihi", "occurred_at", "valor", "tarihi"}
)
_DESC_ALIASES = frozenset(
    {"aciklama", "description", "detay", "memo", "islem", "islem_aciklamasi", "islem aciklamasi"}
)
_AMOUNT_ALIASES = frozenset({"tutar", "amount", "miktar", "meblag", "para", "ucret"})
_CURRENCY_ALIASES = frozenset({"para_birimi", "para birimi", "currency", "doviz", "pb"})
_TYPE_ALIASES = frozenset(
    {"tur", "type", "tip", "islem_turu", "islem turu", "yon", "borc_alacak", "hareket_tipi"}
)
_CATEGORY_ALIASES = frozenset({"kategori", "category", "category_slug", "kategori_kodu"})

_CURRENCY_MAP: dict[str, CurrencyCode] = {
    "TRY": "TRY",
    "TL": "TRY",
    "₺": "TRY",
    "USD": "USD",
    "$": "USD",
    "EUR": "EUR",
    "€": "EUR",
    "GBP": "GBP",
    "£": "GBP",
}

_TYPE_MAP: dict[str, TransactionType] = {
    "income": "income",
    "gelir": "income",
    "alacak": "income",
    "giris": "income",
    "+": "income",
    "expense": "expense",
    "gider": "expense",
    "harcama": "expense",
    "borc": "expense",
    "cikis": "expense",
    "-": "expense",
    "debt_payment": "debt_payment",
    "borc_odemesi": "debt_payment",
    "borc odemesi": "debt_payment",
    "kredi": "debt_payment",
    "kredi_odemesi": "debt_payment",
    "kredi odemesi": "debt_payment",
    "saving": "saving",
    "tasarruf": "saving",
    "birikim": "saving",
}


def _normalize_header(text: str) -> str:
    lowered = text.strip().translate(_TR_CASEFOLD_MAP).lower()
    folded = lowered.translate(_ASCII_TR_MAP)
    return " ".join(folded.replace("-", "_").split())


_CATEGORY_LOOKUP: dict[str, str] = {}
for _slug in SEEDED_CATEGORY_SLUGS:
    _CATEGORY_LOOKUP[_normalize_header(_slug)] = _slug
    _CATEGORY_LOOKUP[_normalize_header(SEEDED_CATEGORY_LABELS_TR[_slug])] = _slug


class CsvImportError(Exception):
    """CSV yükleme/doğrulama hatası (HTTP durum kodu taşır)."""

    def __init__(self, message: str, *, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def compute_transaction_external_hash(
    *,
    occurred_at: str,
    amount_minor: int,
    currency: CurrencyCode,
    tx_type: TransactionType,
    description: str,
) -> str:
    """Mükerrer işlem tespiti için deterministik SHA-256 özeti üretir."""
    norm_desc = " ".join(description.strip().casefold().split())
    canonical = f"{occurred_at}|{amount_minor}|{currency}|{tx_type}|{norm_desc}"
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def decode_csv_bytes(raw: bytes) -> str:
    """2 MB sınırı içinde UTF-8-SIG, UTF-8 veya Windows Türkçe CP1254 kodlamasını çözer."""
    if not raw:
        raise CsvImportError("CSV dosyası boş.", status_code=400)
    if len(raw) > MAX_CSV_BYTES:
        raise CsvImportError(
            "CSV dosyası en fazla 2 MB olabilir.",
            status_code=413,
        )

    for encoding in ("utf-8-sig", "utf-8", "cp1254"):
        try:
            text = raw.decode(encoding)
            if "\x00" in text:
                raise CsvImportError("Dosya geçerli bir metin CSV dosyası değil.", status_code=400)
            return text
        except UnicodeDecodeError:
            continue

    raise CsvImportError(
        "Dosya karakter kodlaması okunamadı. UTF-8 veya Windows-1254 (CP1254) kullanın.",
        status_code=400,
    )


def detect_delimiter(text: str) -> str:
    """İlk satırlardan `,`, `;` veya `\\t` ayırıcısını otomatik algılar."""
    first_lines = [line for line in text.splitlines() if line.strip()][:5]
    if not first_lines:
        raise CsvImportError("CSV dosyasında veri satırı bulunamadı.", status_code=400)
    header_line = first_lines[0]
    counts = {delim: header_line.count(delim) for delim in _SUPPORTED_DELIMITERS}
    best_delim = max(_SUPPORTED_DELIMITERS, key=lambda d: counts[d])
    if counts[best_delim] > 0:
        return best_delim

    sample = "\n".join(first_lines)
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=";,\t")
        if dialect.delimiter in _SUPPORTED_DELIMITERS:
            return dialect.delimiter
    except csv.Error:
        pass
    return ","


def parse_csv_date(raw: str) -> date:
    """`YYYY-MM-DD`, `DD.MM.YYYY`, `DD/MM/YYYY` veya ISO tarih dizgelerini ayrıştırır."""
    cleaned = raw.strip()
    if not cleaned:
        raise ValueError("Tarih alanı boş.")
    # ISO datetime değerlerinde yalnızca tarih kısmını al
    if "T" in cleaned and len(cleaned) >= 10:
        cleaned = cleaned[:10]
    elif " " in cleaned and len(cleaned.split(" ")[0]) == 10:
        cleaned = cleaned.split(" ")[0]

    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    raise ValueError("Geçersiz tarih biçimi (YYYY-AA-GG veya GG.AA.YYYY bekleniyor).")


def _parse_signed_amount(
    raw: str,
    explicit_type: TransactionType | None,
    default_type: TransactionType,
) -> tuple[int, TransactionType]:
    cleaned = raw.strip()
    if not cleaned:
        raise ValueError("Tutar alanı boş.")

    sign: str | None = None
    if cleaned[0] in {"-", "+"}:
        sign = cleaned[0]
        unsigned = cleaned[1:].strip()
    else:
        unsigned = cleaned

    amount_minor = parse_tr_amount_to_minor(unsigned)

    if explicit_type is not None:
        resolved_type = explicit_type
    elif sign == "-":
        resolved_type = "expense"
    elif sign == "+":
        resolved_type = "income"
    else:
        resolved_type = default_type

    return amount_minor, resolved_type


def _resolve_column_index(
    headers: Sequence[str],
    explicit_name: str | None,
    aliases: frozenset[str],
) -> int | None:
    normalized_headers = [_normalize_header(h) for h in headers]
    if explicit_name is not None and explicit_name.strip():
        target = _normalize_header(explicit_name)
        for idx, name in enumerate(normalized_headers):
            if name == target:
                return idx
        raise CsvImportError(f"Eşleştirilen sütun bulunamadı: '{explicit_name}'.", status_code=400)

    for idx, name in enumerate(normalized_headers):
        if name in aliases:
            return idx
    return None


def _parse_currency(raw: str, default_currency: CurrencyCode) -> CurrencyCode:
    cleaned = raw.strip()
    if not cleaned:
        return default_currency
    upper = cleaned.upper()
    if upper in _CURRENCY_MAP:
        return _CURRENCY_MAP[upper]
    raise ValueError(f"Desteklenmeyen para birimi: '{cleaned}'.")


def _parse_type(raw: str) -> TransactionType | None:
    cleaned = raw.strip()
    if not cleaned:
        return None
    if cleaned in _TYPE_MAP:
        return _TYPE_MAP[cleaned]
    norm = _normalize_header(cleaned)
    if norm in _TYPE_MAP:
        return _TYPE_MAP[norm]
    raise ValueError(f"Geçersiz işlem türü: '{cleaned}'.")


def _resolve_category_slug(raw: str, extra_slugs: dict[str, str]) -> str | None:
    cleaned = raw.strip()
    if not cleaned:
        return None
    norm = _normalize_header(cleaned)
    if norm in extra_slugs:
        return extra_slugs[norm]
    return _CATEGORY_LOOKUP.get(norm)


def parse_and_preview_csv(
    *,
    content_text: str,
    existing_hashes: set[str],
    mapping: CsvColumnMapping | None = None,
    default_currency: CurrencyCode = "TRY",
    default_type: TransactionType = "expense",
    available_categories: Sequence[tuple[str, str]] | None = None,
) -> tuple[list[CsvPreviewRowDTO], int, int, int]:
    """CSV metnini doğrular, mükerrerleri ve formül risklerini işaretleyip önizleme üretir.

    Dönüş: `(rows, valid_count, duplicate_count, invalid_count)`.
    `len(rows) == valid_count + duplicate_count + invalid_count`.
    """
    if len(content_text.encode("utf-8")) > MAX_CSV_BYTES:
        raise CsvImportError("CSV içeriği en fazla 2 MB olabilir.", status_code=413)

    delimiter = detect_delimiter(content_text)
    reader = csv.reader(io.StringIO(content_text, newline=""), delimiter=delimiter)

    raw_headers: list[str] | None = None
    for row in reader:
        if any(cell.strip() for cell in row):
            raw_headers = row
            break

    if not raw_headers:
        raise CsvImportError("CSV dosyasında başlık satırı bulunamadı.", status_code=400)

    col_map = mapping or CsvColumnMapping()
    date_idx = _resolve_column_index(raw_headers, col_map.date_col, _DATE_ALIASES)
    desc_idx = _resolve_column_index(raw_headers, col_map.description_col, _DESC_ALIASES)
    amount_idx = _resolve_column_index(raw_headers, col_map.amount_col, _AMOUNT_ALIASES)
    currency_idx = _resolve_column_index(raw_headers, col_map.currency_col, _CURRENCY_ALIASES)
    type_idx = _resolve_column_index(raw_headers, col_map.type_col, _TYPE_ALIASES)
    category_idx = _resolve_column_index(raw_headers, col_map.category_col, _CATEGORY_ALIASES)

    missing_required: list[str] = []
    if date_idx is None:
        missing_required.append("tarih")
    if desc_idx is None:
        missing_required.append("açıklama")
    if amount_idx is None:
        missing_required.append("tutar")
    if missing_required:
        joined = ", ".join(missing_required)
        raise CsvImportError(
            f"Zorunlu CSV sütunları bulunamadı ({joined}). Lütfen sütun eşleştirmesi gönderin.",
            status_code=400,
        )

    assert date_idx is not None and desc_idx is not None and amount_idx is not None

    extra_category_lookup: dict[str, str] = {}
    if available_categories:
        for slug, name in available_categories:
            extra_category_lookup[_normalize_header(slug)] = slug
            extra_category_lookup[_normalize_header(name)] = slug

    preview_rows: list[CsvPreviewRowDTO] = []
    seen_batch_hashes: set[str] = set()
    valid_count = 0
    duplicate_count = 0
    invalid_count = 0
    data_row_number = 0

    for raw_row in reader:
        if not any(cell.strip() for cell in raw_row):
            continue
        data_row_number += 1
        if data_row_number > MAX_CSV_ROWS:
            raise CsvImportError(
                f"Tek seferde en fazla {MAX_CSV_ROWS} satır yüklenebilir.",
                status_code=400,
            )

        def _cell(idx: int | None, source: Sequence[str] = raw_row) -> str:
            if idx is None or idx >= len(source):
                return ""
            return source[idx].strip()

        raw_date = _cell(date_idx)
        raw_desc = _cell(desc_idx)
        raw_amount = _cell(amount_idx)
        raw_currency = _cell(currency_idx)
        raw_type = _cell(type_idx)
        raw_category = _cell(category_idx)

        formula_risk = has_csv_formula_risk(raw_desc)
        safe_desc = neutralize_csv_cell(raw_desc) if raw_desc else ""

        errors: list[str] = []
        occurred_iso: str | None = None
        amount_minor: int | None = None
        currency: CurrencyCode = default_currency
        tx_type: TransactionType = default_type
        explicit_type: TransactionType | None = None
        category_slug: str | None = None

        try:
            occurred_iso = parse_csv_date(raw_date).isoformat()
        except ValueError as exc:
            errors.append(str(exc))

        if not safe_desc:
            errors.append("Açıklama alanı boş.")
        elif len(safe_desc) > 240:
            safe_desc = safe_desc[:240]

        try:
            currency = _parse_currency(raw_currency, default_currency)
        except ValueError as exc:
            errors.append(str(exc))

        try:
            explicit_type = _parse_type(raw_type)
        except ValueError as exc:
            errors.append(str(exc))

        try:
            amount_minor, tx_type = _parse_signed_amount(raw_amount, explicit_type, default_type)
        except ValueError as exc:
            errors.append(str(exc))

        if raw_category:
            category_slug = _resolve_category_slug(raw_category, extra_category_lookup)

        is_valid = len(errors) == 0
        is_duplicate = False
        external_hash: str | None = None

        if is_valid and occurred_iso is not None and amount_minor is not None:
            external_hash = compute_transaction_external_hash(
                occurred_at=occurred_iso,
                amount_minor=amount_minor,
                currency=currency,
                tx_type=tx_type,
                description=safe_desc,
            )
            if external_hash in existing_hashes or external_hash in seen_batch_hashes:
                is_duplicate = True
                duplicate_count += 1
            else:
                seen_batch_hashes.add(external_hash)
                valid_count += 1
        else:
            invalid_count += 1

        preview_rows.append(
            CsvPreviewRowDTO(
                row_number=data_row_number,
                occurred_at=occurred_iso,
                description=safe_desc,
                amount_minor=amount_minor,
                currency=currency,
                type=tx_type,
                category_slug=category_slug,
                is_valid=is_valid,
                is_duplicate=is_duplicate,
                error_message=" ".join(errors) if errors else None,
                external_hash=external_hash,
                formula_risk=formula_risk,
            )
        )

    if data_row_number == 0:
        raise CsvImportError("CSV dosyasında işlenecek veri satırı bulunamadı.", status_code=400)

    return preview_rows, valid_count, duplicate_count, invalid_count


class CsvPreviewCache:
    """Önizlenmiş CSV satırlarını onay adımına kadar kullanıcı kapsamlı bellekte tutar."""

    def __init__(self, max_entries: int = 200) -> None:
        self._max_entries = max_entries
        self._lock = threading.Lock()
        self._items: OrderedDict[tuple[UUID, UUID], list[CsvPreviewRowDTO]] = OrderedDict()

    def put(self, user_id: UUID, import_id: UUID, rows: list[CsvPreviewRowDTO]) -> None:
        key = (user_id, import_id)
        with self._lock:
            self._items[key] = list(rows)
            self._items.move_to_end(key)
            while len(self._items) > self._max_entries:
                self._items.popitem(last=False)

    def get(self, user_id: UUID, import_id: UUID) -> list[CsvPreviewRowDTO] | None:
        key = (user_id, import_id)
        with self._lock:
            rows = self._items.get(key)
            if rows is None:
                return None
            self._items.move_to_end(key)
            return list(rows)

    def pop(self, user_id: UUID, import_id: UUID) -> list[CsvPreviewRowDTO] | None:
        key = (user_id, import_id)
        with self._lock:
            return self._items.pop(key, None)


_DEFAULT_PREVIEW_CACHE = CsvPreviewCache()


def get_csv_preview_cache() -> CsvPreviewCache:
    """Paylaşılan `CsvPreviewCache` örneğini döndürür (testlerde override edilebilir)."""
    return _DEFAULT_PREVIEW_CACHE
