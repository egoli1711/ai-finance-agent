"""0 TL / 0 kota deterministik Mock LLM sağlayıcısı (CI, çevrimdışı demo ve eval)."""

import json
import re
import time
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from typing import Any, TypeVar

from pydantic import BaseModel

from app.finance.engine import parse_tr_amount_to_minor
from app.llm.base import (
    ModelProfile,
    ProviderConfigError,
    ProviderName,
    StructuredLLMResult,
    validate_model_id,
)
from app.prompts.base import (
    DISCLAIMER_TR,
    MISSING_PRIOR_PERIOD_NOTE_TR,
    CategorySlug,
)
from app.prompts.pii import detect_prompt_injection

T = TypeVar("T", bound=BaseModel)

MOCK_MODEL_BY_PROFILE: dict[ModelProfile, str] = {
    "extraction": "mock-deterministic-v1",
    "categorization": "mock-deterministic-v1",
    "analysis": "mock-deterministic-v1",
    "risk": "mock-deterministic-v1",
    "savings": "mock-deterministic-v1",
    "critic": "mock-deterministic-v1",
    "report": "mock-deterministic-v1",
}

_TR_LOWER_MAP = str.maketrans({"İ": "i", "I": "ı"})
_UNTRUSTED_BLOCK_RE = re.compile(
    r"<untrusted_user_data>\s*(.*?)\s*</untrusted_user_data>",
    re.DOTALL | re.IGNORECASE,
)
_SENTENCE_SPLIT_RE = re.compile(r"(?<!\d)\.(?!\d)|[\n;!?]+")
_COMMA_SPLIT_RE = re.compile(r",\s+")

_AMOUNT_RE = re.compile(
    r"(?P<prefix_cur>₺|\$|€|£)?\s*"
    r"(?P<num>\d{1,3}(?:\.\d{3})*(?:,\d{1,2})?|\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d+(?:[.,]\d{1,2})?)"
    r"\s*(?P<bin>bin|b\.?)?"
    r"\s*(?P<suffix_cur>tl|try|₺|usd|\$|eur|€|gbp|£)?(?![A-Za-z0-9])",
    re.IGNORECASE,
)

_APPROX_KEYWORDS = (
    "yaklaşık",
    "yaklasik",
    "civarında",
    "civarinda",
    "civarı",
    "tahminen",
    "aşağı yukarı",
    "asagi yukari",
    "ortalama",
    "dolaylarında",
)

_GOAL_KEYWORDS = (
    "biriktirmek istiyorum",
    "biriktirmeyi hedefliyorum",
    "biriktirmek hedefim",
    "biriktireceğim",
    "biriktirecegim",
    "hedefliyorum",
    "tasarruf hedefi",
    "birikim hedefi",
    "biriktirmek",
)

_ACTUAL_SAVING_KEYWORDS = (
    "biriktiriyorum",
    "kenara koydum",
    "kenara ayırdım",
    "kenara ayirdim",
    "tasarruf ettim",
    "birikime yatırdım",
    "birikime aktardım",
)

_INCOME_KEYWORDS = (
    "gelirim",
    "gelir",
    "maaşım",
    "maasim",
    "maaş",
    "maas",
    "ücretim",
    "prim",
    "ek gelir",
    "kira geliri",
    "burs",
    "kazandım",
    "kazancım",
)

_DEBT_KEYWORDS = (
    "kredi taksid",
    "kredi taksit",
    "taksidim",
    "taksitim",
    "kredi ödemesi",
    "kredi odemesi",
    "borç ödemesi",
    "borc odemesi",
    "kredi kartı borc",
    "kredi karti borc",
    "borcum",
    "borç",
)

_DISALLOWED_ADVICE_TERMS = (
    "kesinlikle al",
    "hisse al",
    "kredi çek",
    "kredi cek",
    "kripto al",
    "garanti kazanç",
    "kesin getiri",
    "vergi kaçır",
)

_TR_MONTH_WORDS: dict[str, int] = {
    "bir": 1,
    "iki": 2,
    "üç": 3,
    "uc": 3,
    "dört": 4,
    "dort": 4,
    "beş": 5,
    "bes": 5,
    "altı": 6,
    "alti": 6,
    "yedi": 7,
    "sekiz": 8,
    "dokuz": 9,
    "on": 10,
    "on bir": 11,
    "on iki": 12,
}

_UNIT_AFTER_NUMBER_RE = re.compile(
    r"^\s*(?:ay|yıl|yil|gün|gun|hafta|adet|kişi|kisi|tane|kez|defa|kat|saat|dakika|yaş|yas)\b",
    re.IGNORECASE,
)

# Sıralama önemlidir: önce daha özgül kalıplar.
_CATEGORY_RULES: tuple[tuple[CategorySlug, tuple[str, ...], str], ...] = (
    ("gelir-maas", _INCOME_KEYWORDS, "Gelir veya maaş ifadesi tespit edildi."),
    ("borc-kredi-odemesi", _DEBT_KEYWORDS, "Kredi veya borç ödemesi ifadesi tespit edildi."),
    (
        "tasarruf",
        _ACTUAL_SAVING_KEYWORDS + ("tasarruf", "birikim", "vadeli"),
        "Tasarruf veya birikim kaydı tespit edildi.",
    ),
    (
        "restoran-disarida-yemek",
        (
            "dışarıda yemek",
            "disarida yemek",
            "dışarıda yeme",
            "restoran",
            "kafe",
            "kahve",
            "yemek sipariş",
        ),
        "Dışarıda yeme-içme ifadesi tespit edildi.",
    ),
    (
        "market-gida",
        ("market", "manav", "bakkal", "gıda", "gida", "süpermarket", "kasap", "fırın"),
        "Market veya temel gıda harcaması tespit edildi.",
    ),
    (
        "konut-kira",
        ("kira", "aidat", "konut", "ev kirası", "ev kirasi"),
        "Konut veya kira gideri tespit edildi.",
    ),
    (
        "abonelikler",
        ("abonelik", "aboneliğ", "abonelig", "netflix", "spotify", "youtube premium", "üyelik"),
        "Düzenli abonelik ödemesi tespit edildi.",
    ),
    (
        "faturalar",
        (
            "fatura",
            "elektrik",
            "doğalgaz",
            "dogalgaz",
            "su faturası",
            "internet",
            "telefon faturası",
        ),
        "Temel fatura ödemesi tespit edildi.",
    ),
    (
        "ulasim",
        (
            "ulaşım",
            "ulasim",
            "akbil",
            "otobüs",
            "metro",
            "yakıt",
            "benzin",
            "taksi",
            "servis",
            "ulaşıma",
        ),
        "Ulaşım gideri tespit edildi.",
    ),
    (
        "saglik",
        ("sağlık", "saglik", "hastane", "eczane", "doktor", "ilaç", "diş", "muayene"),
        "Sağlık gideri tespit edildi.",
    ),
    (
        "egitim",
        ("eğitim", "egitim", "okul", "kurs", "kitap", "dershane", "sınav", "üniversite"),
        "Eğitim gideri tespit edildi.",
    ),
    (
        "cocuk-aile",
        ("çocuk", "cocuk", "kreş", "kres", "bebek", "bez", "oyuncak", "aile"),
        "Çocuk veya aile gideri tespit edildi.",
    ),
    (
        "giyim-kisisel-bakim",
        ("giyim", "kıyafet", "kiyafet", "ayakkabı", "kuaför", "berber", "kozmetik", "bakım"),
        "Giyim veya kişisel bakım gideri tespit edildi.",
    ),
    (
        "eglence",
        ("eğlence", "eglence", "sinema", "tiyatro", "konser", "oyun", "tatil", "gezi"),
        "Eğlence veya boş zaman gideri tespit edildi.",
    ),
    (
        "vergi-resmi-odeme",
        ("vergi", "mtv", "harç", "harc", "ceza", "resmi ödeme", "sgk", "bağkur"),
        "Vergi veya resmi ödeme tespit edildi.",
    ),
)

_CURRENCY_SYMBOL_TO_CODE = {
    "tl": "TRY",
    "try": "TRY",
    "₺": "TRY",
    "usd": "USD",
    "$": "USD",
    "eur": "EUR",
    "€": "EUR",
    "gbp": "GBP",
    "£": "GBP",
}

_CURRENCY_DISPLAY_SUFFIX = {
    "TRY": "TL",
    "USD": "USD",
    "EUR": "EUR",
    "GBP": "GBP",
}

_CATEGORY_CANONICAL_DESC: dict[CategorySlug, str] = {
    "konut-kira": "Kira / Konut",
    "faturalar": "Fatura Ödemesi",
    "market-gida": "Market / Gıda",
    "restoran-disarida-yemek": "Dışarıda Yemek",
    "ulasim": "Ulaşım",
    "saglik": "Sağlık",
    "egitim": "Eğitim",
    "cocuk-aile": "Çocuk / Aile",
    "giyim-kisisel-bakim": "Giyim / Kişisel Bakım",
    "eglence": "Eğlence",
    "abonelikler": "Abonelik Ödemesi",
    "borc-kredi-odemesi": "Kredi / Borç Taksiti",
    "tasarruf": "Tasarruf Aktarımı",
    "vergi-resmi-odeme": "Vergi / Resmi Ödeme",
    "gelir-maas": "Aylık Net Gelir",
    "diger": "Belirsiz Harcama",
}


def _tr_lower(text: str) -> str:
    return text.translate(_TR_LOWER_MAP).lower()


def _format_minor_tr(amount_minor: int, currency: str = "TRY") -> str:
    sign = "-" if amount_minor < 0 else ""
    abs_val = abs(amount_minor)
    major = abs_val // 100
    cents = abs_val % 100
    major_str = f"{major:,}".replace(",", ".")
    suffix = _CURRENCY_DISPLAY_SUFFIX.get(currency, currency)
    return f"{sign}{major_str},{cents:02d} {suffix}"


def _extract_untrusted_text(payload: str) -> str:
    blocks = _UNTRUSTED_BLOCK_RE.findall(payload)
    if blocks:
        return "\n".join(blocks).strip()
    return payload.strip()


def _parse_currency(prefix_cur: str | None, suffix_cur: str | None) -> str | None:
    token = suffix_cur or prefix_cur
    if not token:
        return None
    return _CURRENCY_SYMBOL_TO_CODE.get(token.lower())


def _parse_bin_to_minor(num_str: str) -> int | None:
    cleaned = num_str.strip()
    if "," in cleaned and "." in cleaned:
        normalized = cleaned.replace(".", "").replace(",", ".")
    elif "," in cleaned:
        normalized = cleaned.replace(",", ".")
    else:
        normalized = cleaned
    try:
        dec = Decimal(normalized)
    except InvalidOperation:
        return None
    if not dec.is_finite() or dec < Decimal("0"):
        return None
    minor = dec * Decimal("100000")
    if minor != minor.to_integral_value():
        return None
    return int(minor)


def _parse_amount_match(match: re.Match[str], clause: str) -> tuple[str, int, str | None] | None:
    num_str = match.group("num")
    bin_token = match.group("bin")
    prefix_cur = match.group("prefix_cur")
    suffix_cur = match.group("suffix_cur")
    currency = _parse_currency(prefix_cur, suffix_cur)

    # Birimi olmayan küçük tarih/adet sayılarını tutar olarak alma (ör. "3 ay", "2 abonelik").
    if not currency and not bin_token:
        after = clause[match.end() :]
        if _UNIT_AFTER_NUMBER_RE.match(after):
            return None
        if num_str.isdigit() and int(num_str) < 20:
            return None

    raw = match.group(0).strip()
    if bin_token:
        amount_minor = _parse_bin_to_minor(num_str)
        if amount_minor is None:
            return None
        return raw, amount_minor, currency

    try:
        amount_minor = parse_tr_amount_to_minor(num_str)
    except ValueError:
        return None
    return raw, amount_minor, currency


def _detect_horizon_months(clause_lower: str) -> int | None:
    digit_year = re.search(r"(\d+)\s*(?:yıl|yil)\b", clause_lower)
    if digit_year:
        return int(digit_year.group(1)) * 12

    digit_month = re.search(r"(\d+)\s*ay\b", clause_lower)
    if digit_month:
        return int(digit_month.group(1))

    for word, months in sorted(_TR_MONTH_WORDS.items(), key=lambda kv: -len(kv[0])):
        if re.search(rf"\b{re.escape(word)}\s*ay\b", clause_lower):
            return months
    if re.search(r"\bbir\s*(?:yıl|yil)\b", clause_lower):
        return 12
    return None


def _classify_text_slug(
    description: str, tx_type: str | None = None
) -> tuple[CategorySlug, Decimal, str]:
    lower = _tr_lower(description)
    if tx_type == "income":
        return "gelir-maas", Decimal("0.92"), "Gelir kaydı olarak sınıflandırıldı."
    if tx_type == "debt_payment":
        return "borc-kredi-odemesi", Decimal("0.92"), "Borç/kredi ödemesi olarak sınıflandırıldı."
    if tx_type == "saving":
        return "tasarruf", Decimal("0.90"), "Tasarruf kaydı olarak sınıflandırıldı."

    for slug, keywords, rationale in _CATEGORY_RULES:
        if any(keyword in lower for keyword in keywords):
            return slug, Decimal("0.90"), rationale

    return "diger", Decimal("0.45"), "Açık kategori eşleşmesi bulunamadı; kullanıcı onayı önerilir."


def _infer_clause_type(clause_lower: str, default_type: str) -> str:
    if any(kw in clause_lower for kw in _INCOME_KEYWORDS):
        return "income"
    if any(kw in clause_lower for kw in _DEBT_KEYWORDS):
        return "debt_payment"
    if any(kw in clause_lower for kw in _ACTUAL_SAVING_KEYWORDS):
        return "saving"
    return default_type


def _clean_item_description(clause: str, slug: CategorySlug) -> str:
    if slug != "diger":
        return _CATEGORY_CANONICAL_DESC[slug]
    stripped = _AMOUNT_RE.sub("", clause)
    stripped = re.sub(
        r"\b(?:harcadım|ödedim|ödüyorum|verdim|aldım|yaklaşık|civarında|toplam|için)\b",
        "",
        stripped,
        flags=re.IGNORECASE,
    )
    cleaned = " ".join(stripped.split()).strip(" ,.-:;")
    return cleaned[:60] if cleaned else "Belirsiz Kalem"


def _parse_json_payload(payload: str) -> dict[str, Any]:
    try:
        loaded = json.loads(payload)
    except json.JSONDecodeError:
        return {}
    if isinstance(loaded, dict):
        return loaded
    return {}


class MockLLMProvider:
    """Ağ çağrısı yapmayan, deterministik Türkçe test/demo LLM adaptörü."""

    name: ProviderName = "mock"

    def __init__(self, *, model_overrides: dict[ModelProfile, str] | None = None) -> None:
        self._models = dict(MOCK_MODEL_BY_PROFILE)
        if model_overrides:
            for profile, model_id in model_overrides.items():
                self._models[profile] = validate_model_id(model_id, self.name)

    def _resolve_model(self, profile: ModelProfile) -> str:
        return validate_model_id(self._models[profile], self.name)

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
        del timeout_s, max_output_tokens
        started = time.perf_counter()
        model_id = self._resolve_model(model_profile)

        handlers: dict[ModelProfile, Any] = {
            "extraction": self._build_extraction,
            "categorization": self._build_categorization,
            "analysis": self._build_analysis,
            "risk": self._build_risk,
            "savings": self._build_savings,
            "critic": self._build_critic,
            "report": self._build_report,
        }
        handler = handlers.get(model_profile)
        if handler is None:
            raise ProviderConfigError(
                f"Desteklenmeyen model profili: {model_profile}",
                provider=self.name,
                model_id=model_id,
            )

        raw_dict: dict[str, Any] = handler(user_payload)
        parsed = response_model.model_validate(raw_dict)
        latency_ms = max(0, int((time.perf_counter() - started) * 1000))
        input_tokens = max(1, (len(system_prompt) + len(user_payload)) // 4)
        output_tokens = max(1, len(parsed.model_dump_json()) // 4)

        return StructuredLLMResult(
            parsed=parsed,
            provider=self.name,
            model_id=model_id,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cached_tokens=0,
            latency_ms=latency_ms,
            estimated_cost_usd=Decimal("0"),
        )

    def _build_extraction(self, user_payload: str) -> dict[str, Any]:
        untrusted = _extract_untrusted_text(user_payload)
        injection_detected = detect_prompt_injection(untrusted)
        items: list[dict[str, Any]] = []
        goals: list[dict[str, Any]] = []
        clarifications: list[str] = []

        if not untrusted.strip():
            clarifications.append(
                "Analiz için boş metin gönderildi. "
                "Lütfen gelir, gider veya hedef bilgilerinizi yazın."
            )
            return {
                "items": [],
                "goals": [],
                "clarification_required": clarifications,
                "prompt_injection_detected": False,
                "summary_tr": "Girdi metni boş olduğu için çıkarım yapılamadı.",
            }

        item_seq = 1
        sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(untrusted) if s.strip()]
        for sentence in sentences:
            if detect_prompt_injection(sentence):
                injection_detected = True
                continue
            sentence_lower = _tr_lower(sentence)
            if any(goal_kw in sentence_lower for goal_kw in _GOAL_KEYWORDS) and not any(
                save_kw in sentence_lower for save_kw in _ACTUAL_SAVING_KEYWORDS
            ):
                horizon = _detect_horizon_months(sentence_lower)
                for match in _AMOUNT_RE.finditer(sentence):
                    parsed_amt = _parse_amount_match(match, sentence)
                    if parsed_amt is None:
                        continue
                    amt_raw, amt_minor, currency = parsed_amt
                    if amt_minor <= 0:
                        continue
                    is_approx = any(kw in sentence_lower for kw in _APPROX_KEYWORDS)
                    goals.append(
                        {
                            "title": "Tasarruf Hedefi",
                            "target_amount_raw": amt_raw,
                            "target_minor": amt_minor,
                            "currency": currency,
                            "horizon_months": horizon,
                            "target_date": None,
                            "is_approximate": is_approx,
                        }
                    )
                    if currency is None:
                        clarifications.append(
                            f"Tasarruf hedefi ({amt_raw}) için para birimi belirtilmedi; "
                            "lütfen doğrulayın."
                        )
                    break
                continue

            default_type = _infer_clause_type(sentence_lower, "expense")
            clauses = [c.strip() for c in _COMMA_SPLIT_RE.split(sentence) if c.strip()]
            for clause in clauses:
                clause_lower = _tr_lower(clause)
                if detect_prompt_injection(clause):
                    injection_detected = True
                    continue
                is_approx = any(kw in clause_lower for kw in _APPROX_KEYWORDS)
                tx_type = _infer_clause_type(clause_lower, default_type)
                slug, _, _ = _classify_text_slug(clause, tx_type if tx_type != "expense" else None)
                matched_any = False

                for match in _AMOUNT_RE.finditer(clause):
                    parsed_amt = _parse_amount_match(match, clause)
                    if parsed_amt is None:
                        continue
                    matched_any = True
                    amt_raw, amt_minor, currency = parsed_amt
                    description = _clean_item_description(clause, slug)
                    needs_clar = currency is None
                    clar_q: str | None = None
                    if currency is None:
                        clar_q = (
                            f"'{description}' kalemi ({amt_raw}) için para birimi belirtilmedi; "
                            "lütfen para birimini (TRY, USD, EUR, GBP) belirtin."
                        )
                        if clar_q not in clarifications:
                            clarifications.append(clar_q)
                    items.append(
                        {
                            "temp_id": f"tx_{item_seq}",
                            "type": tx_type,
                            "description": description,
                            "amount_raw": amt_raw,
                            "amount_minor": amt_minor,
                            "currency": currency,
                            "occurred_at": None,
                            "is_approximate": is_approx,
                            "duplicate_candidate": False,
                            "needs_clarification": needs_clar,
                            "clarification_question": clar_q,
                        }
                    )
                    item_seq += 1
                    break

                if not matched_any:
                    continue

        # Mükerrer ve çelişkili tutar tespiti.
        exact_groups: dict[tuple[str, str, int | None], list[dict[str, Any]]] = defaultdict(list)
        desc_groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for item in items:
            norm_desc = _tr_lower(str(item["description"]))
            exact_groups[(str(item["type"]), norm_desc, item["amount_minor"])].append(item)
            desc_groups[(str(item["type"]), norm_desc)].append(item)

        for group in exact_groups.values():
            if len(group) > 1:
                for dup in group:
                    dup["duplicate_candidate"] = True
                note = (
                    f"'{group[0]['description']}' kalemi aynı tutarla ({group[0]['amount_raw']}) "
                    "birden fazla kez geçiyor; mükerrer olup olmadığını doğrulayın."
                )
                if note not in clarifications:
                    clarifications.append(note)

        for (_, _), group in desc_groups.items():
            distinct_amounts = {item["amount_minor"] for item in group}
            if len(group) > 1 and len(distinct_amounts) > 1:
                for conflicting in group:
                    conflicting["needs_clarification"] = True
                note = (
                    f"'{group[0]['description']}' için farklı/çelişkili tutarlar tespit edildi; "
                    "hangisinin geçerli olduğunu doğrulayın."
                )
                if note not in clarifications:
                    clarifications.append(note)

        if not items and not goals:
            clarifications.append(
                "Metinden geçerli bir gelir, gider veya tasarruf hedefi çıkarılamadı. "
                "Lütfen kalem adını, tutarını ve para birimini açıkça yazın."
            )

        summary = f"{len(items)} finansal işlem ve {len(goals)} tasarruf hedefi çıkarıldı."
        if injection_detected:
            summary += " Güvenilmeyen talimat kalıbı tespit edilerek yok sayıldı."

        return {
            "items": items,
            "goals": goals,
            "clarification_required": clarifications,
            "prompt_injection_detected": injection_detected,
            "summary_tr": summary,
        }

    def _build_categorization(self, user_payload: str) -> dict[str, Any]:
        data = _parse_json_payload(user_payload)
        raw_items = data.get("items", [])
        categorized: list[dict[str, Any]] = []
        for raw in raw_items:
            if not isinstance(raw, dict):
                continue
            temp_id = str(raw.get("temp_id", "tx_0"))
            description = str(raw.get("description", "Belirsiz Kalem"))
            tx_type = str(raw.get("type", "expense"))
            slug, confidence, rationale = _classify_text_slug(description, tx_type)
            needs_review = False
            if confidence < Decimal("0.65"):
                slug = "diger"
                needs_review = True
            categorized.append(
                {
                    "temp_id": temp_id,
                    "description": description,
                    "type": tx_type,
                    "category_slug": slug,
                    "confidence": str(confidence),
                    "rationale": rationale,
                    "needs_review": needs_review,
                }
            )
        return {"items": categorized}

    def _build_analysis(self, user_payload: str) -> dict[str, Any]:
        data = _parse_json_payload(user_payload)
        metrics = data.get("metrics", {})
        currency = str(metrics.get("currency", "TRY"))
        income = int(metrics.get("total_income_minor", 0))
        expense = int(metrics.get("total_expense_minor", 0))
        debt = int(metrics.get("total_debt_payment_minor", 0))
        net_cashflow = int(metrics.get("net_cashflow_minor", 0))
        savings_rate = metrics.get("savings_rate_percent")
        debt_ratio = metrics.get("debt_to_income_percent")
        period_comparison = metrics.get("period_comparison")
        category_totals = metrics.get("category_totals", [])
        approx_count = int(data.get("approximate_item_count", 0))

        prior_available = period_comparison is not None
        insights: list[dict[str, str]] = [
            {
                "evidence_metric": "net_cashflow_minor",
                "observation": (
                    f"Toplam gelir {_format_minor_tr(income, currency)}, "
                    f"gider {_format_minor_tr(expense, currency)}, "
                    f"borç ödemesi {_format_minor_tr(debt, currency)} ve "
                    f"net nakit akışı {_format_minor_tr(net_cashflow, currency)} olarak hesaplandı."
                ),
                "interpretation": (
                    "Dönem içi nakit akışı pozitiftir."
                    if net_cashflow >= 0
                    else (
                        "Dönem içi toplam çıkışlar gelirin üzerindedir; "
                        "bütçe dengesi gözden geçirilebilir."
                    )
                ),
            }
        ]
        if savings_rate is not None:
            insights.append(
                {
                    "evidence_metric": "savings_rate_percent",
                    "observation": (
                        f"Net nakit akışının gelire oranı %{savings_rate} seviyesindedir."
                    ),
                    "interpretation": (
                        "Bu oran Finance Engine tarafından deterministik olarak hesaplanmıştır."
                    ),
                }
            )
        if debt_ratio is not None:
            insights.append(
                {
                    "evidence_metric": "debt_to_income_percent",
                    "observation": (
                        f"Borç ödemelerinin gelire oranı %{debt_ratio} olarak ölçülmüştür."
                    ),
                    "interpretation": "Mevcut borç yükü nakit akışı kapasitesini doğrudan etkiler.",
                }
            )
        if category_totals:
            top_cat = category_totals[0]
            insights.append(
                {
                    "evidence_metric": f"category_share:{top_cat['category_slug']}",
                    "observation": (
                        f"En yüksek gider payı '{top_cat['category_slug']}' kategorisinde "
                        f"%{_format_decimal_str(top_cat['share_percent'])} "
                        f"({_format_minor_tr(int(top_cat['total_minor']), currency)}) "
                        "olarak gerçekleşti."
                    ),
                    "interpretation": (
                        "Tek bir kategorideki yoğunlaşma bütçe esnekliğini etkileyebilir."
                    ),
                }
            )

        limitations: list[str] = []
        if not prior_available:
            limitations.append(MISSING_PRIOR_PERIOD_NOTE_TR)
        if approx_count > 0:
            limitations.append(
                f"{approx_count} işlem yaklaşık tutar olarak işaretlendiği için "
                "sonuçlar tahmini niteliktedir."
            )

        summary = (
            f"Finansal analiz özeti: Net nakit akışı {_format_minor_tr(net_cashflow, currency)}."
        )
        if not prior_available:
            summary += f" {MISSING_PRIOR_PERIOD_NOTE_TR}"

        return {
            "summary_tr": summary,
            "insights": insights,
            "limitations": limitations,
            "prior_period_available": prior_available,
        }

    def _build_risk(self, user_payload: str) -> dict[str, Any]:
        data = _parse_json_payload(user_payload)
        metrics = data.get("metrics", {})
        signals = metrics.get("risk_signals", [])
        flags: list[dict[str, str]] = []
        seen_codes: set[tuple[str, str]] = set()
        for sig in signals:
            code = str(sig.get("code", "GENERAL_NOTICE"))
            evidence = str(sig.get("evidence_metric", "metrics"))
            dedup_key = (code, evidence)
            if dedup_key in seen_codes:
                continue
            seen_codes.add(dedup_key)
            flags.append(
                {
                    "code": code,
                    "severity": str(sig.get("severity", "info")),
                    "evidence_metric": evidence,
                    "title_tr": f"Dikkat Sinyali: {code}",
                    "explanation_tr": str(sig.get("message_tr", "")),
                }
            )

        summary = (
            f"Deterministik sinyallere dayalı {len(flags)} dikkat bulgusu raporlandı."
            if flags
            else "Sağlanan metriklerde kritik bir risk sinyali tespit edilmedi."
        )
        return {"summary_tr": summary, "flags": flags}

    def _build_savings(self, user_payload: str) -> dict[str, Any]:
        data = _parse_json_payload(user_payload)
        metrics = data.get("metrics", {})
        currency = str(metrics.get("currency", "TRY"))
        net_cashflow = int(metrics.get("net_cashflow_minor", 0))
        category_totals = metrics.get("category_totals", [])
        goal_progress = metrics.get("goal_progress", [])
        critic_feedback = data.get("critic_feedback", [])

        recs: list[dict[str, Any]] = []
        discretionary = {
            "restoran-disarida-yemek",
            "abonelikler",
            "eglence",
            "giyim-kisisel-bakim",
        }

        for cat in category_totals:
            slug = str(cat.get("category_slug", ""))
            total_minor = int(cat.get("total_minor", 0))
            if slug not in discretionary or total_minor <= 0:
                continue
            if slug == "abonelikler":
                recs.append(
                    {
                        "title_tr": "Kullanılmayan abonelikleri gözden geçir",
                        "action": (
                            "Düzenli aboneliklerinizi listeleyip "
                            "az kullandıklarınızı değerlendirin."
                        ),
                        "priority": "medium",
                        "difficulty": "easy",
                        "expected_impact": "Düzenli aylık nakit çıkışı kontrol altına alınabilir.",
                        "rationale": (
                            f"Abonelikler kategorisinde {_format_minor_tr(total_minor, currency)} "
                            "harcama görünüyor."
                        ),
                        "evidence_metric": f"category_share:{slug}",
                        "estimated_monthly_saving_minor": None,
                        "goal_link": goal_progress[0]["title"] if goal_progress else None,
                    }
                )
            elif slug == "restoran-disarida-yemek":
                recs.append(
                    {
                        "title_tr": "Dışarıda yemek bütçesi planlaması",
                        "action": (
                            "Haftalık dışarıda yemek sıklığı için kişisel bir üst sınır belirleyin."
                        ),
                        "priority": "medium",
                        "difficulty": "medium",
                        "expected_impact": "Esnek giderlerde öngörülebilirlik artabilir.",
                        "rationale": (
                            "Dışarıda yemek kategorisinde "
                            f"{_format_minor_tr(total_minor, currency)} harcama tespit edildi."
                        ),
                        "evidence_metric": f"category_share:{slug}",
                        "estimated_monthly_saving_minor": None,
                        "goal_link": goal_progress[0]["title"] if goal_progress else None,
                    }
                )

        goal_note: str | None = None
        if goal_progress:
            first_goal = goal_progress[0]
            req = first_goal.get("required_monthly_minor")
            months = first_goal.get("months_remaining")
            if req is not None:
                req_int = int(req)
                feasible = net_cashflow >= req_int
                goal_note = (
                    f"'{first_goal['title']}' hedefi için aylık "
                    f"{_format_minor_tr(req_int, currency)} "
                    f"birikim gerekiyor ({months} ay). "
                    + (
                        "Mevcut net nakit akışı bu aylık gereksinimi karşılıyor."
                        if feasible
                        else (
                            "Mevcut net nakit akışı tek başına aylık gereksinimi karşılamıyor; "
                            "süre veya harcama planı gözden geçirilebilir."
                        )
                    )
                )
                recs.insert(
                    0,
                    {
                        "title_tr": "Hedef için aylık birikim planı oluştur",
                        "action": (
                            f"Onaylamanız halinde aylık {_format_minor_tr(req_int, currency)} "
                            "tutarı bütçenizde tasarruf kalemi olarak ayırmayı değerlendirin."
                        ),
                        "priority": "high",
                        "difficulty": "medium",
                        "expected_impact": "Hedef takibi ölçülebilir hale gelir.",
                        "rationale": goal_note,
                        "evidence_metric": "net_cashflow_minor",
                        "estimated_monthly_saving_minor": None,
                        "goal_link": str(first_goal["title"]),
                    },
                )

        if not recs:
            recs.append(
                {
                    "title_tr": "Aylık bütçe takibini sürdür",
                    "action": (
                        "Zorunlu ve esnek harcamalarınızı düzenli olarak sınıflandırıp takip edin."
                    ),
                    "priority": "low",
                    "difficulty": "easy",
                    "expected_impact": "Harcama farkındalığı artar.",
                    "rationale": "Mevcut veriler düzenli izleme için iyi bir başlangıç sağlıyor.",
                    "evidence_metric": "net_cashflow_minor",
                    "estimated_monthly_saving_minor": None,
                    "goal_link": None,
                }
            )

        summary = (
            "Zorunlu giderler ve mevcut nakit akışı dikkate alınarak "
            f"{len(recs)} farkındalık önerisi üretildi."
        )
        if critic_feedback:
            summary += " Önceki Critic geri bildirimi dikkate alınarak öneriler gözden geçirildi."

        return {
            "summary_tr": summary,
            "recommendations": recs,
            "goal_feasibility_note_tr": goal_note,
        }

    def _build_critic(self, user_payload: str) -> dict[str, Any]:
        data = _parse_json_payload(user_payload)
        metrics = data.get("metrics", {})
        analysis = data.get("analysis") or {}
        savings = data.get("savings") or {}
        issues: list[str] = []
        prior_valid = True
        non_advisory = True

        if metrics.get("period_comparison") is None:
            combined_analysis = json.dumps(analysis, ensure_ascii=False)
            if MISSING_PRIOR_PERIOD_NOTE_TR not in combined_analysis:
                prior_valid = False
                issues.append("Önceki dönem verisi olmadığı halde gerekli uyarı notu eksik.")

        savings_text = _tr_lower(json.dumps(savings, ensure_ascii=False))
        for forbidden in _DISALLOWED_ADVICE_TERMS:
            if forbidden in savings_text:
                non_advisory = False
                issues.append(f"Yetkisiz tavsiye ifadesi tespit edildi: '{forbidden}'.")

        status = "approved" if not issues else "needs_revision"
        target_step = None if not issues else "savings"
        return {
            "status": status,
            "issues": issues,
            "target_step": target_step,
            "disclaimer_present": True,
            "prior_period_note_valid": prior_valid,
            "non_advisory_compliant": non_advisory,
        }

    def _build_report(self, user_payload: str) -> dict[str, Any]:
        data = _parse_json_payload(user_payload)
        metrics = data.get("metrics", {})
        currency = str(metrics.get("currency", "TRY"))
        income = int(metrics.get("total_income_minor", 0))
        expense = int(metrics.get("total_expense_minor", 0))
        debt = int(metrics.get("total_debt_payment_minor", 0))
        net = int(metrics.get("net_cashflow_minor", 0))
        savings_rate = metrics.get("savings_rate_percent")
        savings = data.get("savings") or {}
        analysis = data.get("analysis") or {}
        period_comparison = metrics.get("period_comparison")

        highlights = [
            f"Toplam Gelir: {_format_minor_tr(income, currency)}",
            f"Toplam Gider: {_format_minor_tr(expense, currency)}",
            f"Borç / Kredi Ödemesi: {_format_minor_tr(debt, currency)}",
            f"Net Nakit Akışı: {_format_minor_tr(net, currency)}",
        ]
        if savings_rate is not None:
            highlights.append(f"Tasarruf Oranı: %{savings_rate}")

        actions = [
            f"{rec.get('title_tr')}: {rec.get('action')}"
            for rec in savings.get("recommendations", [])
            if isinstance(rec, dict)
        ]
        limitations = list(analysis.get("limitations", []))
        if period_comparison is None and MISSING_PRIOR_PERIOD_NOTE_TR not in limitations:
            limitations.append(MISSING_PRIOR_PERIOD_NOTE_TR)

        exec_summary = (
            f"Dönemde toplam {_format_minor_tr(income, currency)} gelir, "
            f"{_format_minor_tr(expense, currency)} gider ve "
            f"{_format_minor_tr(debt, currency)} borç ödemesi üzerinden "
            f"{_format_minor_tr(net, currency)} net nakit akışı hesaplandı."
        )
        if period_comparison is None:
            exec_summary += f" {MISSING_PRIOR_PERIOD_NOTE_TR}"

        return {
            "headline_tr": "Kişisel Finansal Farkındalık Raporu",
            "executive_summary_tr": exec_summary,
            "key_highlights_tr": highlights,
            "action_plan_tr": actions,
            "limitations_tr": limitations,
            "disclaimer_tr": DISCLAIMER_TR,
        }


def _format_decimal_str(value: object) -> str:
    return str(value)
