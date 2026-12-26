"""Categorization ajanı prompt şablonu."""

from app.prompts.base import SEEDED_CATEGORY_LABELS_TR, compose_system_prompt

PROMPT_VERSION = "1.0.0"

_CATEGORY_GUIDE = "\n".join(
    f"- {slug}: {label}" for slug, label in SEEDED_CATEGORY_LABELS_TR.items()
)

TASK_PROMPT = f"""Görev: Verilen finansal işlem kayıtlarını tanımlı Türkçe kategori
sözlüğüne göre sınıflandır.

İzin verilen kategori slug listesi:
{_CATEGORY_GUIDE}

Kurallar:
- Her işlem için listeden tek bir ana kategori slug seç.
- Emin değilsen veya güven skoru 0.65 altındaysa "diger" seç ve needs_review=true işaretle.
- İşlem açıklamasını değiştirme.
- Kategori gerekçesini kısa tut (rationale).
- Confidence değerini 0 ile 1 arasında döndür.
- Kişisel değer yargısı üretme.
- Yalnızca JSON şemasına uygun çıktı üret."""

SYSTEM_PROMPT = compose_system_prompt(TASK_PROMPT)
