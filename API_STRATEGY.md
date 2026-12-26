# API_STRATEGY.md — LLM Sağlayıcıları, SDK ve Maliyet Stratejisi

> **Doğrulama Tarihi:** 26 Aralık 2026  
> **Kaynak Politikası:** Yalnızca resmî OpenAI, Google AI Studio / Gemini API ve Anthropic Claude dokümantasyonlarında doğrulanan model kimlikleri, SDK sürümleri ve fiyatlar listelenmiştir. Hesap bazlı kota/erişim koşulları canlı API anahtarı sağlandığında FAZ 5 öncesinde ping testiyle ayrıca doğrulanacaktır.

---

## 1. Sağlayıcı Karşılaştırması ve Doğrulanmış Modeller

> **0 TL Eğitim Stratejisi (ADR-011):** Bu proje eğitim amaçlıdır ve **\$0 bütçeyle** çalışacak şekilde yapılandırılmıştır. Varsayılan birincil sağlayıcı **Google AI Studio Free Tier** (`gemini`), ücretsiz yerel yedek **Ollama** (`ollama`), test/CI için ise **Mock Provider** (`mock`) seçilmiştir. OpenAI ve Anthropic ücretli olduğundan opsiyonel adaptör olarak bırakılmıştır.

### 1.1 Google Gemini (Varsayılan Birincil — Ücretsiz Eğitim Katmanı)
- **Resmî SDK:** `google-genai==3.12.0` (PyPI) — `client.models` / `client.interactions.create()`. *(Eski `google-generativeai` paketi **kullanılmaz**.)*
- **Maliyet:** **\$0 (Google AI Studio Free Tier — kredi kartı gerekmez).** Ücretsiz katmanda RPM / TPM / RPD limitleri proje bazlı uygulanır; limit aşımında anında `429 Too Many Requests` döner (günlük kota Pasifik saatine göre gece yarısı sıfırlanır). Gerçek zamanlı kotalar Google AI Studio panelinden izlenir.
- **Gizlilik Uyarısı (Önemli):** Google Free Tier'da girdi/çıktılar model geliştirme amacıyla insan değerlendiriciler tarafından incelenebilir. Bu nedenle **eğitim sürümünde yalnızca sentetik/anonim finans verileri** kullanılacaktır.

| Model ID | Kullanım Profili | Ücretsiz Katman (Free Tier) | Ücretli Referans (1M Token: Girdi / Çıktı) |
| :--- | :--- | :--- | :--- |
| `gemini-2.5-flash-lite` | Ultra düşük kota tüketimli yedek sınıflandırma | **Var (\$0)** | \$0.10 / \$0.40 |
| `gemini-3.8-flash` | Hızlı çıkarım, sınıflandırma, Risk, Critic, Report | **Var (\$0)** | \$0.75 / \$3.75 *(tanıtım)* |
| `gemini-helium` / `gemini-4-hydrogen` | Dengeli analiz ve öneri üretimi | **Var (\$0)** | \$1.50 / \$7.50 |
| `gemini-4-neon` | Güçlü muhakeme (yalnızca ücretli) | Yok | \$3.00 / \$15.00 |
| `gemini-4-carbon` | Amiral gemisi muhakeme (yalnızca ücretli) | Yok | \$4.00 / \$20.00 |

> **ÖNEMLİ DEPRECATION TESPİTİ:** Ana şartname ([AI_Finance_Agent_Antigravity_Proje_Plani.md](./AI_Finance_Agent_Antigravity_Proje_Plani.md) §3.2) içinde yer alan **`gemini-4-argon` deprecated durumdadır** ve trafik otomatik olarak `gemini-4-carbon` / `gemini-4-neon` modellerine yönlendirilmektedir. Bu nedenle projede `gemini-4-argon` **kullanılmayacak**; `.env.example` ve tüm yapılandırmalarda aktif `gemini-3.8-flash` ve `gemini-helium` modelleri kullanılacaktır. Eski `gemini-2.5-pro` ve `gemini-2.5-flash` da aşamalı olarak kaldırılmaktadır.

### 1.2 Ollama (Yedek / Çevrimdışı — %100 Ücretsiz Yerel) ve Mock (Test / 0 Kota)
- **Ollama (`OLLAMA_BASE_URL=http://127.0.0.1:11434/v1`):** OpenAI uyumlu yerel HTTP endpoint üzerinden tamamen ücretsiz ve çevrimdışı çalışır; internet veya API kotası harcamaz (`qwen2.5:7b` vb. donanıma uygun model).
- **Mock Provider (`mock`):** Otomatik unit test, CI ve demo akışlarında **0 kota / \$0** maliyetle deterministik Pydantic uyumlu yanıt döndürür.

### 1.3 OpenAI (Opsiyonel / Ücretli — Eğitim Sürümünde Zorunlu Değil)
- **Resmî SDK:** `openai==3.74.1` (PyPI) · **API Yüzeyi:** **Responses API (`/v1/responses`)**
- **Ek Özellik:** Batch API ile **%50 indirim**. **>272K token** girdilerde uzun bağlam çarpanı tüm isteğe uygulanır.

| Model ID | Kullanım Profili | Girdi / 1M Token (≤272K) | Çıktı / 1M Token (≤272K) | Önbellekli Girdi / 1M |
| :--- | :--- | :--- | :--- | :--- |
| `gpt-6-luna` | Yüksek hacimli çıkarım, sınıflandırma, yönlendirme | **$0.10** | **$0.50** | $0.09 |
| `gpt-6.1-terra` | Dengeli operasyonel doğrulama, Critic, özet | **$1.00** *(>272K: $2.00)* | **$5.00** *(>272K: $7.50)* | — |
| `gpt-6.2-sol` | Genel agent analizi, Savings Coach | **$2.00** *(>272K: $4.00)* | **$10.00** *(>272K: $15.00)* | $0.10 |
| `gpt-6.3-astra` | Karmaşık muhakeme / eval benchmark | **$8.00** *(>272K: $16.00)* | **$40.00** *(>272K: $60.00)* | $0.40 |

- **Kullanımdan Kaldırılan / Kaçınılacak Eski Modeller ve API'ler:** `gpt-3.5-turbo`, erken `gpt-4` / `gpt-4-turbo` snapshot'ları, `o1`, `o3-mini`, `o4-mini` (23 Ekim 2026'da emekliye ayrıldı); eski **Assistants API** (Ağustos 2026'da kapatıldı); `tts-1` / `tts-1-hd` (Ocak 2027'de kapanış).

### 1.4 Anthropic Claude (Opsiyonel / Ücretli — Eğitim Sürümünde Zorunlu Değil)
- **Resmî SDK:** `anthropic==2.25.0` (PyPI) — Messages API.
- **Ek Özellik:** Prompt Caching (cache hit $0.10–$0.20 / 1M) ve Message Batches API (**%50 indirim**).

| Model ID | Kullanım Profili | Girdi / 1M Token | Çıktı / 1M Token | Önbellek Okuma / 1M |
| :--- | :--- | :--- | :--- | :--- |
| `claude-haiku-5-5` | Hızlı, maliyet duyarlı çıkarım/sınıflandırma | **$0.10** *(≤100K; >100K: $2.50)* | **$0.50** | — |
| `claude-sonnet-5-6` | Hız/kalite dengeli agent analizi | **$2.00** | **$10.00** | $0.10 |
| `claude-opus-5-6` | Uzun süreli karmaşık muhakeme | **$4.00** | **$20.00** | $0.20 |
| `claude-fable-5-2` | Üst seviye araştırma/eval | **$8.00** | **$40.00** | $0.20 |

- **Kullanımdan Kaldırılan / Kaçınılacak Eski Modeller:** `claude-opus-3` (emekli), `claude-3.5` / `3.7` varyantları ve ilk `claude-sonnet-4` / `claude-opus-4` aileleri.

---

## 2. `LLMProvider` Adaptör Mimarisi

Agent node'ları sağlayıcı SDK'larını doğrudan import etmez; yalnızca `services/ai-backend/app/llm/` altındaki `LLMProvider` protokolünü çağırır:

- `generate_structured(system_prompt, user_payload, response_model: type[BaseModel], model_profile, timeout_s, max_output_tokens) -> StructuredLLMResult`
- `StructuredLLMResult` içinde: doğrulanmış Pydantic nesnesi, `provider`, `model_id`, `input_tokens`, `output_tokens`, `cached_tokens`, `latency_ms`, `estimated_cost_usd`.
- **Başlangıç dayanıklılığı:** API anahtarı tanımlanmamış ve seçili olmayan sağlayıcılar uygulamanın ayağa kalkmasını engellemez; yalnızca o sağlayıcı çağrıldığında anlaşılır yapılandırma hatası verir.
- **Model doğrulama:** Geçersiz `model_id` için sessizce başka bir modele geçilmez; açık hata kodu (`MODEL_CONFIG_ERROR`) üretilir.

---

## 3. Eğitim Sürümü Maliyet Özeti (0 TL / \$0) ve Kota Yönetimi

- **Varsayılan Maliyet:** **\$0.00 / analiz** — Google AI Studio Free Tier (`gemini-3.8-flash` / `gemini-helium`), yerel **Ollama** veya testlerde **Mock Provider** kullanılır; kredi kartı gerekmez.
- **Kota Dostu Tasarım:** Tüm matematiksel hesaplar deterministik **Finance Engine**'de (0 LLM çağrısı) yapılır. Gerekli olmayan LLM çağrıları üretilmez; Critic en fazla 1 revizyon döngüsüyle sınırlıdır.
- **Ücretli Sağlayıcı Referansı (İleride İsteğe Bağlı):** İleride OpenAI ücretli katmana geçilirse tipik tek analiz tahmini ≈ **\$0.04–\$0.06** civarındadır. *Gerçek token tüketimi FAZ 5–15 benchmark ölçümlerinde `agent_runs` tablosundan izlenecektir.*

---

## 4. Hata Yönetimi, Retry ve Çağrı Bütçesi

| Hata Sınıfı | Politika |
| :--- | :--- |
| Geçici ağ hatası / `5xx` | Sınırlı exponential backoff (en fazla 2 retry, jitter'lı) |
| Rate limit (`429`) | `Retry-After` başlığına uy; en fazla 2 retry; sonra kontrollü hata |
| Bozuk JSON / Pydantic şema hatası | **En fazla 1 kez** schema-repair retry; hâlâ geçersizse reddet (`needs_review`) |
| Yetkisiz API (`401`/`403`) | **Retry etme**; anahtarı loglamadan kritik yapılandırma uyarısı ver |
| Geçersiz `model_id` (`404`/invalid) | **Retry etme**; rastgele yedek modele geçme; açık hata döndür |
| Kritik veri tutarsızlığı | Otomatik öneri üretme; `needs_user_clarification` / `needs_review` döndür |

**Çağrı Bütçesi:** Standart analizde ajan başına 1 çağrı; yalnızca Critic `needs_revision` döndürürse ilgili adım için en fazla 1 ek düzeltme döngüsü. Sonsuz döngüye kesinlikle izin verilmez.

---

## 5. API Anahtarı Güvenliği ve Maliyet Koruma Politikası

- API anahtarları **yalnızca sunucu ortam değişkenlerinde** (`OPENAI_API_KEY`, `GOOGLE_API_KEY`, `ANTHROPIC_API_KEY`) saklanır; frontend'e veya `NEXT_PUBLIC_` altına asla yazılmaz.
- Her sağlayıcı konsolunda **aylık harcama limiti, uyarı eşiği ve kota** yapılandırılmalıdır.
- Anahtarlar düzenli aralıklarla ve şüpheli erişimde derhal döndürülür (rotation prosedürü: `docs/SECURITY.md`).
- Ücretsiz/geliştirme anahtarları ile üretim anahtarları ayrılır.
- Resmî konsol bağlantıları:
  - OpenAI: https://platform.openai.com/api-keys · https://developers.openai.com/api/docs/models
  - Google AI Studio: https://aistudio.google.com/ · https://ai.google.dev/gemini-api/docs/models
  - Anthropic: https://console.anthropic.com/ · https://platform.claude.com/docs/en/models/overview
