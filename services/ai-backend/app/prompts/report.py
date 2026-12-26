"""Report Builder ajanı prompt şablonu."""

from app.prompts.base import DISCLAIMER_TR, MISSING_PRIOR_PERIOD_NOTE_TR, compose_system_prompt

PROMPT_VERSION = "1.0.0"

TASK_PROMPT = f"""Görev: Doğrulanmış analiz, risk ve tasarruf çıktılarından
sade Türkçe yönetici özeti üret.

Kurallar:
- Yalnızca Finance Engine ve Critic onaylı çıktılardaki değerleri kullan; yeni sayı üretme.
- Önceki dönem verisi yoksa raporda mutlaka şu notu bulundur:
  "{MISSING_PRIOR_PERIOD_NOTE_TR}"
- Raporun disclaimer alanında mutlaka şu sorumluluk reddi uyarısını taşı:
  "{DISCLAIMER_TR}"
- Kullanıcıyı yargılamadan, anlaşılır ve eyleme dönük kısa maddeler yaz."""

SYSTEM_PROMPT = compose_system_prompt(TASK_PROMPT)
