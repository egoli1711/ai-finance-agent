# MODEL_MATRIX.md — Geliştirme ve Çalışma Zamanı Model Eşleştirmesi

> **Tarih:** 26 Aralık 2026  
> **Kritik Prensip:** Antigravity geliştirme ortamında kullanılan **subagent modelleri** ile AI Finance Agent ürününün çalışma zamanında API üzerinden çağırdığı **LLM sağlayıcı modelleri** iki tamamen ayrı katmandır ve asla karıştırılmamalıdır.

---

## Bölüm A — Antigravity Geliştirme Ekibi Model Matrisi (Development Models)

Antigravity `invoke_subagent` aracı aşağıdaki model katmanlarını destekler: `inherit` (ana orkestratör modelini miras alır), `pro` (karmaşık analiz/kodlama için üst katman), `flash` (hızlı/ekonomik katman), `flash_lite` (çok hafif işler). Mevcut ana oturum orkestratörü **Gemini Neon (High reasoning)** katmanında çalışmaktadır.

| Geliştirme Ajanı | Subagent Adı | Atanan Antigravity Model Katmanı | Yedek Katman | Seçim Gerekçesi (Maliyet / Karmaşıklık Dengesi) |
| :--- | :--- | :--- | :--- | :--- |
| **AGENT 0** — Chief Architect / Orchestrator | Ana Oturum | **Gemini Neon (High reasoning)** (aktif ana model) | — | Mimari bütünlük, çapraz dosya denetimi, faz kapısı kararları ve uzun bağlam koordinasyonu için en güçlü reasoning katmanı |
| **AGENT 1** — AI Research & Model Specialist | `ai-research-model-specialist` | **`pro`** | `inherit` | Resmî API dokümanlarını çapraz doğrulama, fiyat/deprecation analizi ve tutarsızlık tespiti yüksek analiz kalitesi gerektirir |
| **AGENT 2** — Backend & Database Specialist | `backend-database-specialist` | **`pro`** | `inherit` | FastAPI, PostgreSQL şema/migration, RLS güvenliği ve `Decimal` tabanlı deterministik Finance Engine için güçlü kodlama/reasoning gerekir |
| **AGENT 3** — Multi-Agent AI Engineer | `multi-agent-ai-engineer` | **`inherit`** (veya `pro`) | `pro` | LangGraph durum makinesi, retry/idempotency, prompt injection savunması ve çok sağlayıcılı adaptör mimarisi en kritik mühendislik katmanıdır |
| **AGENT 4** — Frontend & UI/UX Specialist | `frontend-ui-ux-specialist` | **`pro`** *(rutin UI boilerplate için `flash`)* | `inherit` | Next.js App Router, SSR Auth ayrımı, erişilebilirlik, Recharts ve Türkçe fintech UX kalitesi güçlü frontend muhakemesi ister |
| **AGENT 5** — DevOps & Security Engineer | `devops-security-engineer` | **`pro`** | `inherit` | Vercel/Fluid Compute mimarisi, CORS/CSP, RLS/IDOR denetimi, secret yönetimi ve KVKK risk analizi için güçlü güvenlik reasoning'i gerekir |
| **AGENT 6** — QA & Test Engineer | `qa-test-engineer` | **`flash`** *(karmaşık güvenlik/concurrency kök neden analizinde `pro`)* | `pro` | Unit/API/E2E test yazımı, sentetik Türkçe veri üretimi ve hızlı regresyon kontrollerinde ekonomik ve hızlı model maliyeti dengeler |

> **Kullanılabilirlik Kuralı:** Bir model katmanı geçici olarak kullanılamazsa belirtilen yedek katmana geçilir ve bu değişiklik `STATUS.md` dosyasına kaydedilir.

---

## Bölüm B — Ürün Çalışma Zamanı LLM API Model Matrisi (Runtime API Models)

Aşağıdaki tüm model kimlikleri **26 Aralık 2026** itibarıyla resmî sağlayıcı dokümantasyonlarında doğrulanmıştır. Model kimlikleri kod içine gömülmez; ortam değişkenleri (`.env`) üzerinden yapılandırılır. Detaylı fiyat ve SDK bilgileri için [API_STRATEGY.md](./API_STRATEGY.md) dosyasına bakın.

| Runtime Görev / Ajan | Görev Karakteristiği | Birincil ÜCRETSİZ (Google AI Studio Free Tier) | Yedek / Çevrimdışı ÜCRETSİZ (Ollama / Mock) | Opsiyonel Ücretli (OpenAI / Claude) | Maks. Çağrı / Döngü |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Finance Engine** | Matematik, toplam, oran, sapma, hedef hesabı | **LLM YOK (Deterministik Python `Decimal` / `amount_minor`)** | **LLM YOK** | **LLM YOK** | — |
| **Agent 1 — Extraction** | Yüksek hacimli yapılandırılmış JSON çıkarımı, düşük gecikme | `gemini-3.8-flash` (\$0 Free Tier) | `ollama` (`qwen2.5:7b`) / `mock` | `gpt-6-luna` / `claude-haiku-5-5` | 1 (+1 şema onarımı) |
| **Agent 2 — Categorization** | Düşük maliyetli sınıflandırma + confidence skoru | `gemini-3.8-flash` (\$0 Free Tier) | `ollama` / `mock` | `gpt-6-luna` / `claude-haiku-5-5` | 1 (+1 şema onarımı) |
| **Agent 3 — Financial Analysis** | Hesaplanmış metriklerden dengeli içgörü üretimi | `gemini-helium` / `gemini-4-hydrogen` (\$0 Free Tier) | `ollama` / `mock` | `gpt-6.2-sol` / `claude-sonnet-5-6` | 1 |
| **Agent 4 — Risk & Anomaly** | Kural + kanıta dayalı anomali yorumlama | `gemini-3.8-flash` (\$0 Free Tier) | `ollama` / `mock` | `gpt-6.1-terra` / `claude-sonnet-5-6` | 1 |
| **Agent 5 — Savings Coach** | Hedef odaklı, gerçekçi ve dengeli öneri üretimi | `gemini-helium` / `gemini-4-hydrogen` (\$0 Free Tier) | `ollama` / `mock` | `gpt-6.2-sol` / `claude-sonnet-5-6` | 1 (+1 critic düzeltmesi) |
| **Agent 6 — Critic / QA** | Hızlı tutarlılık, tavsiye sınırı ve şema denetimi | `gemini-3.8-flash` (\$0 Free Tier) | `ollama` / `mock` | `gpt-6.1-terra` / `claude-haiku-5-5` | 1 (+1 yeniden kontrol) |
| **Agent 7 — Report Özet** | Doğrulanmış rapor için kısa Türkçe yönetici özeti | `gemini-3.8-flash` (\$0 Free Tier) | `ollama` / `mock` | `gpt-6.1-terra` / `claude-haiku-5-5` | 1 |

> **Daha Düşük Kota Tüketen Ücretsiz Alternatif:** Günlük/dakikalık ücretsiz kota sınırına yaklaşılırsa `gemini-2.5-flash-lite` (\$0 Free Tier) kullanılabilir.  
> **Üst Seviye Karmaşık Muhakeme (Yalnızca Ücretli Opsiyonel):** Varsayılan eğitim akışında kullanılmaz (`gpt-6.3-astra`, `gemini-4-carbon`, `claude-opus-5-6`).

---

## Bölüm C — Maliyet ve Yönlendirme Kuralları

1. **\$0 Eğitim Stratejisi (ADR-011):** Varsayılan birincil sağlayıcı **Google AI Studio Free Tier**, yerel çevrimdışı yedek **Ollama**, otomatik test/CI sağlayıcısı **Mock** olarak yapılandırılır. OpenAI ve Anthropic opsiyoneldir.
2. **Sentetik Veri Kuralı:** Google AI Studio Free Tier kullanılırken yalnızca sentetik/anonim finansal örnekler gönderilir.
3. **Kota Koruma:** Extraction ve Categorization için hızlı hafif modeller seçilir; matematiksel hesaplamalar deterministik Finance Engine'de (0 LLM çağrısı) yapılır; `429` hatasında `Retry-After` beklenir.
4. **Sessiz rastgele model geçişi yasaktır:** Seçilen model ID geçersiz veya erişilemezse yapılandırma hatası açıkça döndürülür.
5. **Telemetry zorunlu:** Her çağrı `agent_runs` tablosunda `model_provider`, `model_id`, `token_usage`, `latency_ms` ve `estimated_cost` alanlarıyla izlenir.
