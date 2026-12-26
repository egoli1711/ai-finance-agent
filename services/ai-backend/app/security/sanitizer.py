"""Girdi temizleme, CSV formül enjeksiyonu nötralizasyonu ve log maskeleme yardımcıları."""

import html
import re

from app.prompts.pii import sha256_redacted, strip_pii

_CSV_DANGEROUS_LEADING = ("=", "+", "-", "@", "\t", "\r")
_CSV_DANGEROUS_AFTER_SPACE = ("=", "+", "-", "@")
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def has_csv_formula_risk(value: str) -> bool:
    """CSV hücresinin tablo formülü olarak yorumlanma riski taşıyıp taşımadığını döndürür."""
    if not value:
        return False
    if value[0] in _CSV_DANGEROUS_LEADING:
        return True
    stripped = value.lstrip(" ")
    return bool(stripped) and stripped[0] in _CSV_DANGEROUS_AFTER_SPACE


def neutralize_csv_cell(value: str) -> str:
    """Riskli CSV başlangıç karakterlerini tek tırnak (`'`) önekiyle etkisizleştirir."""
    cleaned = _CONTROL_CHARS_RE.sub("", value)
    if has_csv_formula_risk(cleaned):
        return f"'{cleaned}"
    return cleaned


def escape_text(value: str) -> str:
    """Metin içeriğini HTML/XML çıktıları için güvenli biçimde kaçırır."""
    return html.escape(value, quote=True)


def redact_log_text(text: str) -> str:
    """Ham kullanıcı finansal metnini loglara yazmadan güvenli özet etiketine dönüştürür."""
    redacted, categories = strip_pii(text)
    digest = sha256_redacted(redacted)[:12]
    pii_label = ",".join(categories) if categories else "none"
    return f"[redacted len={len(text)} pii={pii_label} hash={digest}]"
