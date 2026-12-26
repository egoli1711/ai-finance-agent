"""FastAPI API v1 entegrasyon, IDOR izolasyonu, CSV enjeksiyon ve hız sınırı testleri."""

from collections.abc import Generator
from typing import Any, TypeVar
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.api.v1.analysis import get_workflow_provider
from app.llm.base import ModelProfile, ProviderName, StructuredLLMResult
from app.llm.mock_provider import MockLLMProvider
from app.main import app
from app.prompts.pii import wrap_untrusted_user_data
from app.repositories.store import InMemoryFinanceRepository, get_repository
from app.security.auth import (
    AuthenticatedUser,
    SupabaseJWTVerifier,
    get_current_user,
    get_jwt_verifier,
)
from app.security.rate_limit import RateLimiter, get_rate_limiter
from app.services.csv_import import CsvPreviewCache, get_csv_preview_cache

T = TypeVar("T", bound=BaseModel)

USER_A = AuthenticatedUser(
    user_id=UUID("11111111-1111-4111-8111-111111111111"),
    email="user-a-synthetic@example.invalid",
    role="authenticated",
)
USER_B = AuthenticatedUser(
    user_id=UUID("22222222-2222-4222-8222-222222222222"),
    email="user-b-synthetic@example.invalid",
    role="authenticated",
)


class _ClarificationAwareMockProvider:
    """`needs_input` sonrası kullanıcı netleştirme yanıtını simüle eden test sağlayıcısı."""

    name: ProviderName = "mock"

    def __init__(self) -> None:
        self._delegate = MockLLMProvider()

    def generate_structured(
        self,
        system_prompt: str,
        user_payload: str,
        response_model: type[T],
        model_profile: ModelProfile,
        *,
        timeout_s: float = 30.0,
        max_output_tokens: int = 2048,
    ) -> StructuredLLMResult[T]:
        effective_payload = user_payload
        if (
            model_profile == "extraction"
            and "Ek kullanıcı açıklamaları:" in user_payload
            and "TRY" in user_payload
        ):
            effective_payload = wrap_untrusted_user_data("Maaşım 52.000 TL. Kira 18.000 TL.")
        return self._delegate.generate_structured(
            system_prompt,
            effective_payload,
            response_model,
            model_profile,
            timeout_s=timeout_s,
            max_output_tokens=max_output_tokens,
        )


@pytest.fixture
def api_env() -> Generator[dict[str, Any], None, None]:
    """İzole InMemory repository, kullanıcı değiştirme ve taze RateLimiter sağlar."""
    repo = InMemoryFinanceRepository()
    limiter = RateLimiter(requests_per_minute=30)
    preview_cache = CsvPreviewCache()
    active_user: dict[str, AuthenticatedUser] = {"current": USER_A}
    provider: dict[str, Any] = {"current": MockLLMProvider()}

    app.dependency_overrides[get_repository] = lambda: repo
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    app.dependency_overrides[get_csv_preview_cache] = lambda: preview_cache
    app.dependency_overrides[get_current_user] = lambda: active_user["current"]
    app.dependency_overrides[get_workflow_provider] = lambda: provider["current"]

    client = TestClient(app)
    try:
        yield {
            "client": client,
            "repo": repo,
            "limiter": limiter,
            "active_user": active_user,
            "provider": provider,
        }
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize(
    ("method", "path", "json_body"),
    [
        ("GET", "/api/v1/transactions", None),
        ("GET", "/api/v1/budgets", None),
        ("GET", "/api/v1/goals", None),
        ("GET", "/api/v1/dashboard/summary", None),
        ("POST", "/api/v1/analysis", {"raw_text": "Maaşım 50.000 TL", "currency": "TRY"}),
        (
            "POST",
            "/api/v1/imports/preview",
            {"filename": "test.csv", "content": "tarih,aciklama,tutar\n2026-03-01,Test,100\n"},
        ),
        ("GET", "/api/v1/reports", None),
        ("GET", "/api/v1/account/export", None),
    ],
)
def test_all_protected_endpoints_require_bearer_auth(
    method: str,
    path: str,
    json_body: dict[str, Any] | None,
) -> None:
    """Kimlik doğrulama override'ı olmadan tüm korumalı uç noktalar 401 döndürmelidir."""
    verifier = SupabaseJWTVerifier(
        supabase_url="https://synthetic-project.supabase.invalid",
        audience="authenticated",
    )
    app.dependency_overrides[get_jwt_verifier] = lambda: verifier
    app.dependency_overrides[get_repository] = InMemoryFinanceRepository
    try:
        client = TestClient(app)
        res = client.request(method, path, json=json_body)
        assert res.status_code == 401
        assert res.json()["error"]["code"] == "UNAUTHORIZED"
    finally:
        app.dependency_overrides.clear()


def test_transactions_budgets_goals_dashboard_crud_and_idor_isolation(
    api_env: dict[str, Any],
) -> None:
    """İşlem, bütçe, hedef CRUD, dashboard özeti ve çapraz kullanıcı 404 IDOR izolasyonu."""
    client: TestClient = api_env["client"]
    active_user: dict[str, AuthenticatedUser] = api_env["active_user"]

    # User A: İşlem oluştur
    tx_inc_res = client.post(
        "/api/v1/transactions",
        json={
            "type": "income",
            "category_slug": "gelir-maas",
            "description": "Aylık Maaş",
            "amount_minor": 5_200_000,
            "currency": "TRY",
            "occurred_at": "2026-03-10",
        },
    )
    assert tx_inc_res.status_code == 201
    tx_exp_res = client.post(
        "/api/v1/transactions",
        json={
            "type": "expense",
            "category_slug": "market-gida",
            "description": '=HYPERLINK("http://evil.invalid","Market")',
            "amount_minor": 650_000,
            "currency": "TRY",
            "occurred_at": "2026-03-12",
        },
    )
    assert tx_exp_res.status_code == 201
    tx_exp_id = tx_exp_res.json()["id"]
    assert tx_exp_res.json()["description"].startswith("'=")

    patch_tx = client.patch(
        f"/api/v1/transactions/{tx_exp_id}",
        json={"description": "Sentetik Market", "amount_minor": 700_000},
    )
    assert patch_tx.status_code == 200
    assert patch_tx.json()["amount_minor"] == 700_000

    # User A: Bütçe CRUD
    budget_res = client.post(
        "/api/v1/budgets",
        json={
            "category_slug": "market-gida",
            "period_year": 2026,
            "period_month": 3,
            "limit_minor": 500_000,
            "currency": "TRY",
        },
    )
    assert budget_res.status_code == 201
    budget_id = budget_res.json()["id"]

    # User A: Hedef CRUD
    goal_res = client.post(
        "/api/v1/goals",
        json={
            "title": "Acil Durum Fonu",
            "target_minor": 2_000_000,
            "current_minor": 500_000,
            "currency": "TRY",
            "target_date": "2026-06-30",
        },
    )
    assert goal_res.status_code == 201
    goal_id = goal_res.json()["id"]

    # User A: Dashboard summary
    summary_res = client.get("/api/v1/dashboard/summary?year=2026&month=3&currency=TRY")
    assert summary_res.status_code == 200
    summary = summary_res.json()
    assert summary["total_income_minor"] == 5_200_000
    assert summary["total_expense_minor"] == 700_000
    assert summary["net_cashflow_minor"] == 4_500_000
    assert summary["budget_variances"][0]["is_over_budget"] is True
    assert len(summary["goal_progress"]) == 1

    # User B: IDOR kontrolü -> liste boş ve User A kaynaklarında 404
    active_user["current"] = USER_B
    assert client.get("/api/v1/transactions").json() == []
    assert client.get("/api/v1/budgets").json() == []
    assert client.get("/api/v1/goals").json() == []

    assert (
        client.patch(f"/api/v1/transactions/{tx_exp_id}", json={"amount_minor": 1}).status_code
        == 404
    )
    assert client.delete(f"/api/v1/transactions/{tx_exp_id}").status_code == 404
    assert (
        client.patch(f"/api/v1/budgets/{budget_id}", json={"limit_minor": 100}).status_code == 404
    )
    assert client.delete(f"/api/v1/budgets/{budget_id}").status_code == 404
    assert client.patch(f"/api/v1/goals/{goal_id}", json={"current_minor": 100}).status_code == 404
    assert client.delete(f"/api/v1/goals/{goal_id}").status_code == 404

    # User A tekrar silme işlemini yapabilmelidir
    active_user["current"] = USER_A
    assert client.delete(f"/api/v1/transactions/{tx_exp_id}").status_code == 204
    assert client.delete(f"/api/v1/budgets/{budget_id}").status_code == 204
    assert client.delete(f"/api/v1/goals/{goal_id}").status_code == 204


def test_analysis_completed_does_not_save_transactions_when_false_and_recommendation_patch(
    api_env: dict[str, Any],
) -> None:
    """`save_extracted_transactions: false` iken `transactions` tablosuna yazılmamalıdır."""
    client: TestClient = api_env["client"]
    active_user: dict[str, AuthenticatedUser] = api_env["active_user"]

    res = client.post(
        "/api/v1/analysis",
        json={
            "raw_text": (
                "Maaşım 52.000 TL. Kira 18.000 TL, market 6.500 TL, "
                "abonelik 400 TL. Kredi taksitim 5.000 TL."
            ),
            "period_start": "2026-03-01",
            "period_end": "2026-03-31",
            "currency": "TRY",
            "save_extracted_transactions": False,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "completed"
    assert body["summary"]["total_income_minor"] == 5_200_000
    assert body["summary"]["net_cashflow_minor"] == 2_210_000
    assert len(body["recommendations"]) >= 1

    # İşlemler otomatik kaydedilmemiş olmalı
    assert client.get("/api/v1/transactions").json() == []

    # Öneri kabul / red / erteleme ve IDOR 404
    rec_id = body["recommendations"][0]["id"]
    assert rec_id is not None
    for next_status in ("accepted", "deferred", "rejected"):
        patch_res = client.patch(
            f"/api/v1/recommendations/{rec_id}",
            json={"user_status": next_status},
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["user_status"] == next_status

    active_user["current"] = USER_B
    assert (
        client.patch(
            f"/api/v1/recommendations/{rec_id}",
            json={"user_status": "accepted"},
        ).status_code
        == 404
    )
    assert client.get(f"/api/v1/analysis/{body['job_id']}").status_code == 404


def test_analysis_clarifications_and_cancel_with_idor_protection(
    api_env: dict[str, Any],
) -> None:
    """Eksik para biriminde `needs_input` -> `/clarifications` ile tamamlanma ve `/cancel` testi."""
    client: TestClient = api_env["client"]
    active_user: dict[str, AuthenticatedUser] = api_env["active_user"]
    api_env["provider"]["current"] = _ClarificationAwareMockProvider()

    # 1. Eksik para birimi -> needs_input
    res = client.post(
        "/api/v1/analysis",
        json={
            "raw_text": "Maaşım 52.000, kira 18.000.",
            "period_start": "2026-03-01",
            "period_end": "2026-03-31",
            "currency": "TRY",
            "save_extracted_transactions": False,
        },
    )
    assert res.status_code == 200
    job = res.json()
    assert job["status"] == "needs_input"
    assert len(job["clarification_questions"]) > 0
    job_id = job["job_id"]

    # 2. Yabancı kullanıcı cancel / clarification -> 404
    active_user["current"] = USER_B
    assert client.post(f"/api/v1/analysis/{job_id}/cancel").status_code == 404
    assert (
        client.post(
            f"/api/v1/analysis/{job_id}/clarifications",
            json={"answers": ["Para birimi TRY"]},
        ).status_code
        == 404
    )

    # 3. User A clarifications ile devam -> completed
    active_user["current"] = USER_A
    resumed = client.post(
        f"/api/v1/analysis/{job_id}/clarifications",
        json={"answers": ["Para birimi TRY (TL) cinsindendir."]},
    )
    assert resumed.status_code == 200
    resumed_body = resumed.json()
    assert resumed_body["status"] == "completed"
    assert resumed_body["summary"]["total_income_minor"] == 5_200_000

    # 4. Başka bir needs_input işini iptal et
    pending = client.post(
        "/api/v1/analysis",
        json={
            "raw_text": "Market 1.500 harcadım.",
            "currency": "TRY",
            "save_extracted_transactions": False,
        },
    ).json()
    assert pending["status"] == "needs_input"
    cancelled = client.post(f"/api/v1/analysis/{pending['job_id']}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"


def test_csv_import_preview_cp1254_formula_injection_duplicates_and_confirm(
    api_env: dict[str, Any],
) -> None:
    """JSON ve CP1254 multipart CSV önizleme, formül nötralizasyonu, mükerrerlik ve onay."""
    client: TestClient = api_env["client"]

    # Mevcut işlem (mükerrer tespiti için)
    seed_tx = client.post(
        "/api/v1/transactions",
        json={
            "type": "expense",
            "category_slug": "market-gida",
            "description": "Mevcut Market",
            "amount_minor": 50_000,
            "currency": "TRY",
            "occurred_at": "2026-03-01",
        },
    )
    assert seed_tx.status_code == 201

    # 1. Frontend JSON payload biçimi ile preview
    json_csv = (
        "Tarih;Açıklama;Tutar;Tür;Kategori\n"
        "01.03.2026;Mevcut Market;500,00;Gider;market-gida\n"
        "02.03.2026;=SUM(A1:A2);1.250,50;Gider;diger\n"
        "03.03.2026;Aylık Maaş;52.000,00;Gelir;gelir-maas\n"
    )
    preview_res = client.post(
        "/api/v1/imports/preview",
        json={
            "filename": "ekstre.csv",
            "content": json_csv,
            "default_currency": "TRY",
            "mapping": {
                "date_col": "Tarih",
                "description_col": "Açıklama",
                "amount_col": "Tutar",
                "currency_col": None,
                "type_col": "Tür",
                "category_col": "Kategori",
            },
        },
    )
    assert preview_res.status_code == 200
    preview = preview_res.json()
    assert preview["total_rows"] == 3
    assert preview["duplicate_rows"] == 1
    assert preview["valid_rows"] == 2
    assert preview["rows"][0]["is_duplicate"] is True
    assert preview["rows"][1]["formula_risk"] is True
    assert preview["rows"][1]["description"] == "'=SUM(A1:A2)"

    # Preview aşamasında yeni kayıt yazılmamış olmalı
    assert len(client.get("/api/v1/transactions").json()) == 1

    # 2. Confirm + double-confirm 409
    import_id = preview["import_id"]
    confirm_res = client.post(
        "/api/v1/imports/confirm",
        json={"import_id": import_id, "selected_row_numbers": [1, 2, 3]},
    )
    assert confirm_res.status_code == 200
    confirm_body = confirm_res.json()
    assert confirm_body["status"] == "confirmed"
    assert confirm_body["imported_rows"] == 2
    assert confirm_body["skipped_duplicates"] == 1

    double_confirm = client.post(
        "/api/v1/imports/confirm",
        json={"import_id": import_id},
    )
    assert double_confirm.status_code == 409

    # 3. Windows CP1254 `;` CSV multipart yükleme testi
    cp1254_bytes = ("Tarih;Açıklama;Tutar\r\n05.03.2026;Şehir İçi Ulaşım Öğle;350,75\r\n").encode(
        "cp1254"
    )
    cp_res = client.post(
        "/api/v1/imports/preview",
        files={"file": ("cp1254-ekstre.csv", cp1254_bytes, "text/csv")},
        data={"default_currency": "TRY"},
    )
    assert cp_res.status_code == 200
    cp_body = cp_res.json()
    assert cp_body["valid_rows"] == 1
    assert cp_body["rows"][0]["description"] == "Şehir İçi Ulaşım Öğle"
    assert cp_body["rows"][0]["amount_minor"] == 35_075


def test_reports_pdf_generation_download_and_idor_isolation(api_env: dict[str, Any]) -> None:
    """Rapor oluşturma, geçerli %PDF- indirme ve çapraz kullanıcı 404 kontrolü."""
    client: TestClient = api_env["client"]
    active_user: dict[str, AuthenticatedUser] = api_env["active_user"]

    client.post(
        "/api/v1/transactions",
        json={
            "type": "income",
            "category_slug": "gelir-maas",
            "description": "Sentetik Maaş",
            "amount_minor": 5_200_000,
            "currency": "TRY",
            "occurred_at": "2026-03-05",
        },
    )

    create_res = client.post(
        "/api/v1/reports",
        json={
            "title": "Mart 2026 Türkçe Finans Özeti (ŞĞÜİÖÇ)",
            "period_start": "2026-03-01",
            "period_end": "2026-03-31",
            "currency": "TRY",
        },
    )
    assert create_res.status_code == 201
    report_id = create_res.json()["id"]

    download_res = client.get(f"/api/v1/reports/{report_id}/download")
    assert download_res.status_code == 200
    assert download_res.headers["content-type"].startswith("application/pdf")
    assert download_res.content.startswith(b"%PDF-")
    assert len(download_res.content) > 500

    # User B erişmeye çalışırsa 404
    active_user["current"] = USER_B
    assert client.get(f"/api/v1/reports/{report_id}/download").status_code == 404
    assert client.delete(f"/api/v1/reports/{report_id}").status_code == 404

    active_user["current"] = USER_A
    assert client.delete(f"/api/v1/reports/{report_id}").status_code == 204


def test_account_consents_export_and_delete_request(api_env: dict[str, Any]) -> None:
    """KVKK onay kaydı, veri dışa aktarımı ve hesap silme talebi akışı."""
    client: TestClient = api_env["client"]

    consent_res = client.post(
        "/api/v1/account/consents",
        json={"consent_type": "ai_processing", "version": "1.0", "accepted": True},
    )
    assert consent_res.status_code == 201
    assert consent_res.json()["accepted"] is True

    export_res = client.get("/api/v1/account/export")
    assert export_res.status_code == 200
    export_body = export_res.json()
    assert export_body["user_id"] == str(USER_A.user_id)
    assert len(export_body["data"]["user_consents"]) == 1

    del_res = client.post(
        "/api/v1/account/delete-request",
        json={"confirmation": True, "reason": "Sentetik test talebi"},
    )
    assert del_res.status_code == 200
    del_body = del_res.json()
    assert del_body["request_recorded"] is True
    assert isinstance(del_body["message_tr"], str) and len(del_body["message_tr"]) > 10
    assert UUID(del_body["audit_event_id"])


def test_rate_limiter_returns_429_with_retry_after(api_env: dict[str, Any]) -> None:
    """RateLimiter limiti aşıldığında 429 RATE_LIMIT_EXCEEDED ve Retry-After dönmelidir."""
    client: TestClient = api_env["client"]
    strict_limiter = RateLimiter(requests_per_minute=2)
    app.dependency_overrides[get_rate_limiter] = lambda: strict_limiter

    payload = {
        "raw_text": "Maaşım 50.000 TL. Kira 15.000 TL.",
        "currency": "TRY",
        "save_extracted_transactions": False,
    }
    assert client.post("/api/v1/analysis", json=payload).status_code == 200
    assert client.post("/api/v1/analysis", json=payload).status_code == 200

    limited = client.post("/api/v1/analysis", json=payload)
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
    retry_after = limited.headers.get("Retry-After")
    assert retry_after is not None and int(retry_after) >= 1
    assert uuid4()  # sanity check
