"""FAZ 13: Türkçe Unicode destekli PDF rapor üretim servisi (`fpdf2`)."""

from collections.abc import Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from fpdf import FPDF

from app.prompts.base import DISCLAIMER_TR, SEEDED_CATEGORY_LABELS_TR
from app.schemas.common import CurrencyCode

_FONT_FAMILY = "ReportUnicode"
_FONT_CANDIDATES: tuple[tuple[str, str], ...] = (
    (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\segoeuib.ttf"),
    (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\arialbd.ttf"),
    (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ),
    (
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ),
    (
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    ),
)

_ASCII_FALLBACK_MAP = str.maketrans(
    {
        "ğ": "g",
        "Ğ": "G",
        "ü": "u",
        "Ü": "U",
        "ş": "s",
        "Ş": "S",
        "ı": "i",
        "İ": "I",
        "ö": "o",
        "Ö": "O",
        "ç": "c",
        "Ç": "C",
        "₺": "TL",
        "—": "-",
        "–": "-",
        "•": "-",
    }
)

_SEVERITY_LABELS_TR: dict[str, str] = {
    "high": "Yüksek",
    "medium": "Orta",
    "low": "Düşük",
    "info": "Bilgi",
}

_DIFFICULTY_LABELS_TR: dict[str, str] = {
    "easy": "Kolay",
    "medium": "Orta",
    "hard": "Zor",
}

_STATUS_LABELS_TR: dict[str, str] = {
    "pending": "Beklemede",
    "accepted": "Kabul Edildi",
    "rejected": "Reddedildi",
    "deferred": "Ertelendi",
}


def _discover_unicode_font() -> tuple[Path, Path] | None:
    for regular_str, bold_str in _FONT_CANDIDATES:
        regular = Path(regular_str)
        if regular.is_file():
            bold = Path(bold_str)
            return regular, bold if bold.is_file() else regular
    return None


_CATEGORY_LABELS_BY_STR: dict[str, str] = {
    str(slug): label for slug, label in SEEDED_CATEGORY_LABELS_TR.items()
}


def _font_supports_char(font_path: Path, char: str) -> bool:
    try:
        from fontTools.ttLib import TTFont  # type: ignore[import-untyped]

        with TTFont(str(font_path)) as tt:
            cmap = tt.getBestCmap()
            return bool(cmap and ord(char) in cmap)
    except Exception:
        return False


def _format_minor_amount(
    amount_minor: int | None,
    currency: CurrencyCode,
    *,
    supports_tl_symbol: bool,
) -> str:
    """Tam sayı minor unit tutarını binary float kullanmadan Türkçe biçimde döndürür."""
    if amount_minor is None:
        return "-"
    sign = "-" if amount_minor < 0 else ""
    major, minor = divmod(abs(int(amount_minor)), 100)
    major_grouped = f"{major:,}".replace(",", ".")
    unit = (
        "₺"
        if (currency == "TRY" and supports_tl_symbol)
        else ("TL" if currency == "TRY" else currency)
    )
    return f"{sign}{major_grouped},{minor:02d} {unit}"


def _format_percent(raw_value: Any) -> str:
    if raw_value is None:
        return "-"
    text = str(raw_value).strip()
    if not text:
        return "-"
    return f"%{text.replace('.', ',')}"


def _category_label(slug: Any) -> str:
    if not isinstance(slug, str) or not slug:
        return "Diğer"
    return _CATEGORY_LABELS_BY_STR.get(slug, slug)


class _FinanceReportPDF(FPDF):
    """Her sayfada zorunlu sorumluluk reddi alt bilgisi basan özel FPDF sınıfı."""

    def __init__(
        self,
        *,
        font_family: str,
        unicode_enabled: bool,
        disclaimer: str,
    ) -> None:
        super().__init__(orientation="P", unit="mm", format="A4")
        self._font_name = font_family
        self._unicode_enabled = unicode_enabled
        self._disclaimer = self._safe(disclaimer)
        self.set_margins(left=14, top=14, right=14)
        self.set_auto_page_break(auto=True, margin=22)

    def _safe(self, text: Any) -> str:
        raw = "" if text is None else str(text)
        if self._unicode_enabled:
            return raw.replace("\r\n", "\n").replace("\r", "\n")
        return (
            raw.translate(_ASCII_FALLBACK_MAP).encode("latin-1", errors="replace").decode("latin-1")
        )

    def footer(self) -> None:
        self.set_y(-18)
        self.set_draw_color(203, 213, 225)
        self.line(14, self.get_y(), 196, self.get_y())
        self.ln(2)
        self.set_font(self._font_name, "", 7)
        self.set_text_color(100, 116, 139)
        self.set_x(14)
        self.multi_cell(158, 3.5, self._disclaimer, new_x="LMARGIN", new_y="NEXT")
        self.set_xy(174, -14)
        self.cell(22, 5, self._safe(f"Sayfa {self.page_no()}/{{nb}}"), align="R")

    def write_section_title(self, label: str, *, ai_badge: bool = False) -> None:
        self.ln(4)
        self.set_font(self._font_name, "B", 11)
        if ai_badge:
            self.set_fill_color(238, 242, 255)
            self.set_text_color(55, 48, 163)
            self.cell(0, 7, self._safe(f"  {label}"), fill=True, new_x="LMARGIN", new_y="NEXT")
        else:
            self.set_text_color(15, 23, 42)
            self.cell(0, 7, self._safe(label), new_x="LMARGIN", new_y="NEXT")
            self.set_draw_color(16, 185, 129)
            self.set_line_width(0.5)
            self.line(14, self.get_y(), 196, self.get_y())
            self.set_line_width(0.2)
        self.ln(2)


def generate_report_pdf(
    title: str,
    period_start: date | None,
    period_end: date | None,
    currency: CurrencyCode,
    summary: dict[str, Any] | None,
    categories: Sequence[dict[str, Any]],
    risks: Sequence[dict[str, Any]],
    recommendations: Sequence[dict[str, Any]],
    report_summary: str | None,
    disclaimer: str = DISCLAIMER_TR,
) -> bytes:
    """Türkçe karakter destekli (`ğüşıöçĞÜŞİÖÇ₺`) finansal farkındalık PDF raporu üretir."""
    discovered = _discover_unicode_font()
    unicode_enabled = discovered is not None
    font_family = _FONT_FAMILY if unicode_enabled else "helvetica"
    supports_tl_symbol = False

    pdf = _FinanceReportPDF(
        font_family=font_family,
        unicode_enabled=unicode_enabled,
        disclaimer=disclaimer or DISCLAIMER_TR,
    )
    if discovered is not None:
        regular_path, bold_path = discovered
        pdf.add_font(font_family, "", str(regular_path))
        pdf.add_font(font_family, "B", str(bold_path))
        supports_tl_symbol = _font_supports_char(regular_path, "₺")

    pdf.alias_nb_pages()
    pdf.set_title(pdf._safe(title))
    pdf.set_creator("AI Finance Agent")
    pdf.add_page()

    # Üst başlık bandı
    pdf.set_fill_color(15, 23, 42)
    pdf.rect(14, 14, 182, 26, style="F")
    pdf.set_xy(19, 18)
    pdf.set_font(font_family, "B", 15)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(0, 7, pdf._safe(title), new_x="LMARGIN", new_y="NEXT")

    period_label = (
        f"{period_start.isoformat()} - {period_end.isoformat()}"
        if period_start and period_end
        else (
            period_start.isoformat()
            if period_start
            else (period_end.isoformat() if period_end else "Tüm Seçili Kayıtlar")
        )
    )
    generated_at = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    pdf.set_x(19)
    pdf.set_font(font_family, "", 8.5)
    pdf.set_text_color(203, 213, 225)
    pdf.cell(
        0,
        5,
        pdf._safe(
            f"Dönem: {period_label}   |   Para Birimi: {currency}   |   Oluşturma: {generated_at}"
        ),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.set_x(19)
    pdf.set_text_color(110, 231, 183)
    pdf.cell(0, 5, pdf._safe("Eğitim ve Finansal Farkındalık Raporu (Deterministik Özet + AI)"))
    pdf.set_y(44)

    # Deterministik KPI Özeti
    pdf.write_section_title("Deterministik Finansal Özet")
    if summary:
        kpi_rows = [
            (
                "Toplam Gelir",
                _format_minor_amount(
                    summary.get("total_income_minor"),
                    currency,
                    supports_tl_symbol=supports_tl_symbol,
                ),
            ),
            (
                "Toplam Gider",
                _format_minor_amount(
                    summary.get("total_expense_minor"),
                    currency,
                    supports_tl_symbol=supports_tl_symbol,
                ),
            ),
            (
                "Borç / Kredi Ödemeleri",
                _format_minor_amount(
                    summary.get("total_debt_payment_minor"),
                    currency,
                    supports_tl_symbol=supports_tl_symbol,
                ),
            ),
            (
                "Tasarruf Aktarımı",
                _format_minor_amount(
                    summary.get("total_saving_minor"),
                    currency,
                    supports_tl_symbol=supports_tl_symbol,
                ),
            ),
            (
                "Net Nakit Akışı",
                _format_minor_amount(
                    summary.get("net_cashflow_minor"),
                    currency,
                    supports_tl_symbol=supports_tl_symbol,
                ),
            ),
            ("Tasarruf Oranı", _format_percent(summary.get("savings_rate_percent"))),
            ("Borç / Gelir Oranı", _format_percent(summary.get("debt_to_income_percent"))),
        ]
        pdf.set_fill_color(241, 245, 249)
        pdf.set_draw_color(203, 213, 225)
        pdf.set_text_color(15, 23, 42)
        pdf.set_font(font_family, "B", 9)
        pdf.cell(112, 7, pdf._safe("Metrik"), border=1, fill=True)
        pdf.cell(
            70, 7, pdf._safe("Değer"), border=1, fill=True, align="R", new_x="LMARGIN", new_y="NEXT"
        )

        pdf.set_font(font_family, "", 9)
        for idx, (label, val) in enumerate(kpi_rows):
            bg = idx % 2 == 1
            pdf.set_fill_color(248, 250, 252)
            pdf.cell(112, 6.5, pdf._safe(label), border=1, fill=bg)
            pdf.cell(
                70, 6.5, pdf._safe(val), border=1, fill=bg, align="R", new_x="LMARGIN", new_y="NEXT"
            )
    else:
        pdf.set_font(font_family, "", 9)
        pdf.set_text_color(71, 85, 105)
        pdf.cell(
            0,
            6,
            pdf._safe("Bu dönem için özet metrik kaydı bulunmuyor."),
            new_x="LMARGIN",
            new_y="NEXT",
        )

    # Yönetici özeti
    if report_summary:
        pdf.write_section_title("Yönetici Özeti (AI Tarafından Oluşturuldu)", ai_badge=True)
        pdf.set_font(font_family, "", 9)
        pdf.set_text_color(30, 41, 59)
        pdf.multi_cell(pdf.epw, 5, pdf._safe(report_summary), new_x="LMARGIN", new_y="NEXT")

    # Kategori dağılımı
    pdf.write_section_title("Kategori Bazlı Gider Dağılımı")
    if categories:
        pdf.set_fill_color(241, 245, 249)
        pdf.set_draw_color(203, 213, 225)
        pdf.set_text_color(15, 23, 42)
        pdf.set_font(font_family, "B", 8.5)
        pdf.cell(86, 6.5, pdf._safe("Kategori"), border=1, fill=True)
        pdf.cell(42, 6.5, pdf._safe("Tutar"), border=1, fill=True, align="R")
        pdf.cell(28, 6.5, pdf._safe("Pay"), border=1, fill=True, align="R")
        pdf.cell(
            26,
            6.5,
            pdf._safe("İşlem"),
            border=1,
            fill=True,
            align="R",
            new_x="LMARGIN",
            new_y="NEXT",
        )

        pdf.set_font(font_family, "", 8.5)
        for idx, cat in enumerate(categories):
            bg = idx % 2 == 1
            pdf.set_fill_color(248, 250, 252)
            label = _category_label(cat.get("category_slug"))
            amount_str = _format_minor_amount(
                cat.get("total_minor"), currency, supports_tl_symbol=supports_tl_symbol
            )
            share_str = _format_percent(cat.get("share_percent"))
            tx_count = str(cat.get("transaction_count", 0))
            pdf.cell(86, 6, pdf._safe(label), border=1, fill=bg)
            pdf.cell(42, 6, pdf._safe(amount_str), border=1, fill=bg, align="R")
            pdf.cell(28, 6, pdf._safe(share_str), border=1, fill=bg, align="R")
            pdf.cell(
                26,
                6,
                pdf._safe(tx_count),
                border=1,
                fill=bg,
                align="R",
                new_x="LMARGIN",
                new_y="NEXT",
            )
    else:
        pdf.set_font(font_family, "", 9)
        pdf.set_text_color(71, 85, 105)
        pdf.cell(
            0,
            6,
            pdf._safe("Bu dönemde gider kategorisi kaydı bulunmuyor."),
            new_x="LMARGIN",
            new_y="NEXT",
        )

    # Kanıta dayalı risk sinyalleri
    pdf.write_section_title("Kanıta Dayalı Risk ve Dikkat Sinyalleri")
    if risks:
        pdf.set_font(font_family, "", 8.5)
        for risk in risks:
            severity_raw = str(risk.get("severity", "info"))
            severity_tr = _SEVERITY_LABELS_TR.get(severity_raw, severity_raw)
            code = str(risk.get("code", ""))
            evidence = str(risk.get("evidence") or risk.get("evidence_metric") or "")
            message = str(risk.get("message_tr", ""))

            pdf.set_text_color(153, 27, 27) if severity_raw == "high" else (
                pdf.set_text_color(146, 64, 14)
                if severity_raw == "medium"
                else pdf.set_text_color(30, 64, 175)
            )
            pdf.set_font(font_family, "B", 8.5)
            header_line = f"[{severity_tr}] {code}"
            if evidence:
                header_line = f"{header_line} ({evidence})"
            pdf.multi_cell(pdf.epw, 4.5, pdf._safe(header_line), new_x="LMARGIN", new_y="NEXT")
            pdf.set_font(font_family, "", 8.5)
            pdf.set_text_color(51, 65, 85)
            pdf.multi_cell(pdf.epw, 4.5, pdf._safe(f"  {message}"), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1)
    else:
        pdf.set_font(font_family, "", 9)
        pdf.set_text_color(71, 85, 105)
        pdf.cell(
            0,
            6,
            pdf._safe("Belirgin bir risk sinyali tespit edilmedi."),
            new_x="LMARGIN",
            new_y="NEXT",
        )

    # Ayrı "AI Tarafından Oluşturuldu" öneriler bölümü
    pdf.write_section_title(
        "AI Tarafından Oluşturuldu — Tasarruf ve Farkındalık Önerileri", ai_badge=True
    )
    if recommendations:
        for idx, rec in enumerate(recommendations, start=1):
            rec_title = str(rec.get("title", f"Öneri {idx}"))
            action = str(rec.get("action", ""))
            rationale = str(rec.get("rationale", ""))
            difficulty_raw = str(rec.get("difficulty", "medium"))
            difficulty_tr = _DIFFICULTY_LABELS_TR.get(difficulty_raw, difficulty_raw)
            priority = rec.get("priority", 3)
            status_raw = str(rec.get("user_status", "pending"))
            status_tr = _STATUS_LABELS_TR.get(status_raw, status_raw)
            impact_str = _format_minor_amount(
                rec.get("estimated_impact_minor"), currency, supports_tl_symbol=supports_tl_symbol
            )

            pdf.set_font(font_family, "B", 9)
            pdf.set_text_color(30, 27, 75)
            pdf.multi_cell(
                pdf.epw, 5, pdf._safe(f"{idx}. {rec_title}"), new_x="LMARGIN", new_y="NEXT"
            )
            pdf.set_font(font_family, "", 8)
            pdf.set_text_color(79, 70, 229)
            pdf.multi_cell(
                pdf.epw,
                4,
                pdf._safe(
                    f"Öncelik: P{priority}  |  Zorluk: {difficulty_tr}  |  "
                    f"Tahmini Aylık Etki: {impact_str}  |  Durum: {status_tr}"
                ),
                new_x="LMARGIN",
                new_y="NEXT",
            )
            pdf.set_font(font_family, "", 8.5)
            pdf.set_text_color(30, 41, 59)
            if action:
                pdf.multi_cell(
                    pdf.epw, 4.5, pdf._safe(f"Aksiyon: {action}"), new_x="LMARGIN", new_y="NEXT"
                )
            if rationale:
                pdf.multi_cell(
                    pdf.epw, 4.5, pdf._safe(f"Gerekçe: {rationale}"), new_x="LMARGIN", new_y="NEXT"
                )
            pdf.ln(2)
    else:
        pdf.set_font(font_family, "", 9)
        pdf.set_text_color(71, 85, 105)
        pdf.multi_cell(
            pdf.epw,
            5,
            pdf._safe(
                "Bu rapor doğrudan deterministik işlemlerden oluşturuldu; "
                "henüz AI tasarruf önerisi eklenmemiştir."
            ),
            new_x="LMARGIN",
            new_y="NEXT",
        )

    return bytes(pdf.output())
