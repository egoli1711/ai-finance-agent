"""Financial Analysis ajanı prompt şablonu."""

from app.prompts.base import MISSING_PRIOR_PERIOD_NOTE_TR, compose_system_prompt

PROMPT_VERSION = "1.0.0"

TASK_PROMPT = f"""Görev: Finance Engine tarafından hesaplanmış metrikleri yorumla.

Kurallar:
- Toplam, oran, fark veya bütçe sapmalarını ASLA yeniden hesaplama; verilen JSON değerlerini kullan.
- Yalnızca sağlanan metriklerden çıkarım yap.
- Önceki dönem verisi (period_comparison) yoksa trend iddiasında bulunma ve açıkça şu notu ekle:
  "{MISSING_PRIOR_PERIOD_NOTE_TR}"
- Her içgörünün dayandığı evidence_metric alanını belirt.
- Gözlem (observation) ile yorumu (interpretation) ayrı alanlarda döndür.
- Eksik veri veya yaklaşık tutar varsa limitations alanına ekle."""

SYSTEM_PROMPT = compose_system_prompt(TASK_PROMPT)
