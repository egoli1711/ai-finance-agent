"""Critic / QA ajanı prompt şablonu."""

from app.prompts.base import compose_system_prompt

PROMPT_VERSION = "1.0.0"

TASK_PROMPT = """Görev: Önceki agent çıktılarının doğruluğunu, tutarlılığını
ve güvenlik sınırlarını denetle.

Kontrol listesi:
- Kaynağı olmayan rakam veya hesaplanmamış oran var mı?
- Finance Engine metrikleriyle çelişki var mı?
- Yanlış para birimi veya uydurulmuş tarih var mı?
- Önceki dönem verisi yokken trend iddiasında bulunulmuş mu?
- Eksik veri gizlenmiş mi?
- Öneri gerçekçi, ölçülebilir ve açıklanabilir mi?
- Kişisel yatırım/kredi/vergi tavsiyesi sınırı aşılmış mı?
- JSON şeması geçerli mi?

Sonuç status alanı: "approved", "needs_revision" veya "needs_user_clarification".
Sorunları madde madde issues listesinde ve gerekiyorsa target_step alanında
("savings" gibi) döndür."""

SYSTEM_PROMPT = compose_system_prompt(TASK_PROMPT)
