"""FAZ 12: CSV içe aktarma önizleme ve açık kullanıcı onaylı kayıt uç noktaları."""

import json
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import ValidationError
from starlette.datastructures import UploadFile

from app.api.v1._deps import CurrentUserDep, RepoDep
from app.finance.models import TransactionType
from app.repositories.store import FinanceRepository, RepositoryConflictError
from app.schemas.common import CurrencyCode
from app.schemas.finance import TransactionCreate, TransactionRecord
from app.schemas.imports import (
    CsvColumnMapping,
    CsvConfirmRequest,
    CsvConfirmResponseDTO,
    CsvPreviewJsonRequest,
    CsvPreviewResponseDTO,
    CsvPreviewRowDTO,
)
from app.security.sanitizer import neutralize_csv_cell
from app.services.csv_import import (
    MAX_CSV_BYTES,
    CsvImportError,
    CsvPreviewCache,
    compute_transaction_external_hash,
    decode_csv_bytes,
    get_csv_preview_cache,
    parse_and_preview_csv,
    parse_csv_date,
)

router = APIRouter()

PreviewCacheDep = Annotated[CsvPreviewCache, Depends(get_csv_preview_cache)]
_VALID_CURRENCIES: frozenset[str] = frozenset({"TRY", "USD", "EUR", "GBP"})
_VALID_TYPES: frozenset[str] = frozenset({"income", "expense", "debt_payment", "saving"})


def _collect_existing_hashes(repo: FinanceRepository, user_id: UUID) -> set[str]:
    """Kullanıcının hem `external_hash` hem manuel işlemlerinin kanonik özetlerini toplar."""
    hashes = set(repo.list_transaction_hashes(user_id))
    for tx in repo.list_transactions(user_id, limit=5000):
        hashes.add(
            compute_transaction_external_hash(
                occurred_at=tx.occurred_at[:10],
                amount_minor=tx.amount_minor,
                currency=tx.currency,
                tx_type=tx.type,
                description=tx.description,
            )
        )
    return hashes


def _safe_filename(raw_name: str | None) -> str:
    candidate = Path(raw_name or "import.csv").name.strip()
    if not candidate:
        return "import.csv"
    return candidate[:255]


@router.post(
    "/preview",
    response_model=CsvPreviewResponseDTO,
    summary="CSV dosyasını veya metnini doğrular ve önizleme döndürür",
)
async def preview_csv_import(
    request: Request,
    current_user: CurrentUserDep,
    repo: RepoDep,
    preview_cache: PreviewCacheDep,
) -> CsvPreviewResponseDTO:
    """Multipart dosya yüklemesi veya JSON gövdesiyle CSV önizleme üretir.

    Bu uç nokta `transactions` tablosuna hiçbir kayıt yazmaz.
    """
    content_type = (request.headers.get("content-type") or "").lower()
    mapping: CsvColumnMapping | None = None
    default_currency: CurrencyCode = "TRY"
    default_type: TransactionType = "expense"
    filename = "import.csv"
    content_text = ""

    try:
        if "multipart/form-data" in content_type:
            form = await request.form()
            uploaded = form.get("file")
            if not isinstance(uploaded, UploadFile):
                raise CsvImportError("Multipart istekte 'file' alanı zorunludur.", status_code=400)
            filename = _safe_filename(uploaded.filename)
            raw_bytes = await uploaded.read(MAX_CSV_BYTES + 1)
            content_text = decode_csv_bytes(raw_bytes)

            raw_mapping = form.get("mapping")
            if isinstance(raw_mapping, str) and raw_mapping.strip():
                try:
                    mapping = CsvColumnMapping.model_validate(json.loads(raw_mapping))
                except (ValueError, ValidationError) as exc:
                    raise CsvImportError("Geçersiz sütun eşleştirme JSON verisi.") from exc

            raw_currency = form.get("default_currency")
            if isinstance(raw_currency, str) and raw_currency.strip():
                cand_curr = raw_currency.strip().upper()
                if cand_curr not in _VALID_CURRENCIES:
                    raise CsvImportError(f"Desteklenmeyen para birimi: '{cand_curr}'.")
                default_currency = cand_curr  # type: ignore[assignment]

            raw_type = form.get("default_type")
            if isinstance(raw_type, str) and raw_type.strip():
                cand_type = raw_type.strip().lower()
                if cand_type not in _VALID_TYPES:
                    raise CsvImportError(f"Geçersiz varsayılan işlem türü: '{cand_type}'.")
                default_type = cand_type  # type: ignore[assignment]
        else:
            raw_body = await request.body()
            if len(raw_body) > MAX_CSV_BYTES * 2:
                raise CsvImportError("CSV içeriği en fazla 2 MB olabilir.", status_code=413)
            try:
                parsed_json = json.loads(raw_body.decode("utf-8"))
                req = CsvPreviewJsonRequest.model_validate(parsed_json)
            except (UnicodeDecodeError, ValueError, ValidationError) as exc:
                raise CsvImportError("Geçersiz JSON CSV önizleme isteği.") from exc
            filename = _safe_filename(req.filename)
            content_text = req.content
            mapping = req.mapping
            default_currency = req.default_currency
            default_type = req.default_type

        existing_hashes = _collect_existing_hashes(repo, current_user.user_id)
        categories = repo.list_categories(current_user.user_id)
        cat_pairs = [(cat.slug, cat.name) for cat in categories]

        rows, valid_count, duplicate_count, invalid_count = parse_and_preview_csv(
            content_text=content_text,
            existing_hashes=existing_hashes,
            mapping=mapping,
            default_currency=default_currency,
            default_type=default_type,
            available_categories=cat_pairs,
        )
    except CsvImportError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    import_id = uuid4()
    repo.create_import_record(
        current_user.user_id,
        filename=filename,
        total_rows=len(rows),
        imported_rows=0,
        duplicate_rows=duplicate_count,
        invalid_rows=invalid_count,
        status="previewed",
        import_id=import_id,
    )
    preview_cache.put(current_user.user_id, import_id, rows)

    return CsvPreviewResponseDTO(
        import_id=import_id,
        filename=filename,
        total_rows=len(rows),
        valid_rows=valid_count,
        duplicate_rows=duplicate_count,
        invalid_rows=invalid_count,
        rows=rows,
    )


@router.post(
    "/confirm",
    response_model=CsvConfirmResponseDTO,
    summary="Önizlenen CSV satırlarından seçilen geçerli kayıtları içe aktarır",
)
def confirm_csv_import(
    payload: CsvConfirmRequest,
    current_user: CurrentUserDep,
    repo: RepoDep,
    preview_cache: PreviewCacheDep,
) -> CsvConfirmResponseDTO:
    """Kullanıcının açıkça onayladığı geçerli ve mükerrer olmayan CSV satırlarını kaydeder."""
    import_rec = repo.get_import_record(current_user.user_id, payload.import_id)
    if import_rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="İçe aktarma kaydı bulunamadı.",
        )
    if import_rec.get("status") != "previewed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Bu içe aktarma işlemi daha önce sonuçlandırılmış.",
        )

    candidate_rows: list[CsvPreviewRowDTO] | None = None
    if payload.rows is not None:
        candidate_rows = [
            CsvPreviewRowDTO(
                row_number=r.row_number,
                occurred_at=r.occurred_at,
                description=neutralize_csv_cell(r.description),
                amount_minor=r.amount_minor,
                currency=r.currency,
                type=r.type,
                category_slug=r.category_slug,
                is_valid=r.is_valid,
                is_duplicate=r.is_duplicate,
                error_message=None,
            )
            for r in payload.rows
        ]
    else:
        candidate_rows = preview_cache.get(current_user.user_id, payload.import_id)

    if candidate_rows is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Önizleme verisi bulunamadı veya süresi doldu. Lütfen dosyayı tekrar yükleyin.",
        )

    selected_set = (
        set(payload.selected_row_numbers) if payload.selected_row_numbers is not None else None
    )
    existing_hashes = _collect_existing_hashes(repo, current_user.user_id)
    batch_hashes: set[str] = set()
    imported: list[TransactionRecord] = []
    skipped_duplicates = 0
    skipped_invalid = 0

    for row in candidate_rows:
        if selected_set is not None and row.row_number not in selected_set:
            continue
        if (
            not row.is_valid
            or row.occurred_at is None
            or row.amount_minor is None
            or not row.description.strip()
        ):
            skipped_invalid += 1
            continue
        if row.is_duplicate:
            skipped_duplicates += 1
            continue

        try:
            occurred_date = parse_csv_date(row.occurred_at)
        except ValueError:
            skipped_invalid += 1
            continue

        safe_desc = neutralize_csv_cell(row.description)[:240]
        ext_hash = compute_transaction_external_hash(
            occurred_at=occurred_date.isoformat(),
            amount_minor=row.amount_minor,
            currency=row.currency,
            tx_type=row.type,
            description=safe_desc,
        )
        if ext_hash in existing_hashes or ext_hash in batch_hashes:
            skipped_duplicates += 1
            continue

        try:
            created = repo.create_transaction(
                current_user.user_id,
                TransactionCreate(
                    category_slug=row.category_slug,
                    type=row.type,
                    description=safe_desc,
                    amount_minor=row.amount_minor,
                    currency=row.currency,
                    occurred_at=occurred_date,
                    is_approximate=False,
                    source="csv_import",
                    external_hash=ext_hash,
                ),
            )
            imported.append(created)
            batch_hashes.add(ext_hash)
            existing_hashes.add(ext_hash)
        except RepositoryConflictError:
            skipped_duplicates += 1

    preview_cache.pop(current_user.user_id, payload.import_id)
    repo.update_import_record(
        current_user.user_id,
        payload.import_id,
        status="confirmed",
        imported_rows=len(imported),
        duplicate_rows=int(import_rec.get("duplicate_rows", 0)),
        invalid_rows=int(import_rec.get("invalid_rows", 0)),
    )
    repo.create_audit_event(
        current_user.user_id,
        event_type="csv_import_confirmed",
        resource_type="import",
        resource_id=str(payload.import_id),
        metadata_json={
            "imported_rows": len(imported),
            "skipped_duplicates": skipped_duplicates,
            "skipped_invalid": skipped_invalid,
        },
    )

    return CsvConfirmResponseDTO(
        import_id=payload.import_id,
        status="confirmed",
        imported_rows=len(imported),
        skipped_duplicates=skipped_duplicates,
        skipped_invalid=skipped_invalid,
        transactions=imported,
    )
