# AGENTS.md — AI Finance Agent Ekip Yapısı ve Çalışma Kuralları

> **Proje:** AI Finance Agent — Çok Ajanlı Kişisel Finans ve Harcama Yönetim Platformu  
> **Güncelleme Tarihi:** 26 Aralık 2026  
> **Ana Şartname:** [AI_Finance_Agent_Antigravity_Proje_Plani.md](./AI_Finance_Agent_Antigravity_Proje_Plani.md)  
> **Geçerli Faz:** FAZ 0 — Analiz, Mimari Hazırlık ve Ekip Kurulumu (Kullanıcı Onayı Bekleniyor)

Bu doküman iki farklı ajan katmanını kesin biçimde ayırır:

1. **Geliştirme Ekibi Ajanları (Antigravity Subagents — AGENT 0..6):** Yazılımı tasarlayan, kodlayan, denetleyen ve test eden mühendislik ekibi.
2. **Uygulama İçi Çalışma Zamanı Ajanları (Runtime LangGraph Agents — Agent 0..7 + Finance Engine):** Ürünün son kullanıcıya hizmet veren finansal analiz iş akışındaki ajanlar.

Bu iki katmandaki modeller ve sorumluluklar birbirine karıştırılmamalıdır. Model eşleştirmesi için [MODEL_MATRIX.md](./MODEL_MATRIX.md) dosyasına bakın.

---

## 1. Geliştirme Ekibi Ajanları (Antigravity Subagents)

Antigravity ortamında `define_subagent` aracıyla **6 uzman subagent** tanımlanmış ve ana orkestratör (**AGENT 0**) tarafından koordine edilecek biçimde yapılandırılmıştır.

| Kod | Rol | Antigravity Subagent Adı | Yetki Profili | Sorumlu Olduğu Dizin / Dosya Sınırları |
| :--- | :--- | :--- | :--- | :--- |
| **AGENT 0** | Chief Architect / Orchestrator | Ana Oturum Ajanı (Orchestrator) | Tam orkestrasyon, denetim, entegrasyon, faz kapısı | Kök dokümanlar (`AGENTS.md`, `ARCHITECTURE.md`, `DECISIONS.md`, `STATUS.md`, `TASKS.md`, `MODEL_MATRIX.md`, `API_STRATEGY.md`), `packages/shared-contracts/` onayı ve çapraz inceleme |
| **AGENT 1** | AI Research & Model Specialist | `ai-research-model-specialist` | Salt okunur (`Write: false`, `MCP: false`, `Subagents: false`) | Doğrudan dosya düzenlemez; araştırma raporlarını, model/fiyat/deprecation bulgularını AGENT 0'a iletir |
| **AGENT 2** | Backend & Database Specialist | `backend-database-specialist` | Kod yazma (`Write: true`, `MCP: false`, `Subagents: false`) | `services/ai-backend/app/{api,finance,schemas,repositories,security}/`, `supabase/migrations/`, `supabase/seed.sql` |
| **AGENT 3** | Multi-Agent AI Engineer | `multi-agent-ai-engineer` | Kod yazma (`Write: true`, `MCP: false`, `Subagents: false`) | `services/ai-backend/app/{agents,workflows,prompts,llm}/` |
| **AGENT 4** | Frontend & UI/UX Specialist | `frontend-ui-ux-specialist` | Kod yazma (`Write: true`, `MCP: false`, `Subagents: false`) | `apps/web/` |
| **AGENT 5** | DevOps & Security Engineer | `devops-security-engineer` | Kod yazma + MCP (`Write: true`, `MCP: true`, `Subagents: false`) | `.github/`, `vercel.json`, `.env.example`, `.gitignore`, `docs/SECURITY.md`, dağıtım ve güvenlik yapılandırmaları |
| **AGENT 6** | QA & Test Engineer | `qa-test-engineer` | Kod yazma (`Write: true`, `MCP: false`, `Subagents: false`) | `services/ai-backend/tests/`, `apps/web/tests/`, Playwright E2E ve sentetik değerlendirme paketleri, `supabase/tests/` |

> **Önemli Not:** Her subagent yalnızca yukarıda tanımlı dizin sınırları içinde değişiklik yapabilir. Çapraz dosya değişikliği gerektiğinde önce AGENT 0'a bildirilir ve sözleşme (contract) düzeyinde koordinasyon kurulur.

---

## 2. Uzman Ajan Sorumlulukları ve Teslimat Kapıları

### AGENT 0 — Chief Architect / Orchestrator
- Tüm geliştirme sürecini ve faz geçişlerini yönetir.
- Görevleri ilgili uzman ajana dağıtır; bağımsız işleri paralel çalıştırır.
- Çakışan eş zamanlı dosya değişikliklerini engeller.
- Ortak veri sözleşmelerini (Pydantic / OpenAPI / TypeScript tipleri) kilitler.
- Her faz sonunda kod kalitesini, güvenliği ve test çıktılarının tutarlılığını denetler.
- `STATUS.md` dosyasını günceller, faz raporunu sunar ve **kullanıcı onayı olmadan sonraki faza geçmez**.

### AGENT 1 — AI Research & Model Specialist (`ai-research-model-specialist`)
- OpenAI, Google Gemini ve Anthropic Claude resmî dokümantasyonlarını inceler.
- Model kimliklerini, SDK'ları, structured output/tool use yeteneklerini, fiyatlandırmayı ve token limitlerini doğrular.
- Kullanımdan kaldırılmış (deprecated/retired) model kimliklerini ve eski SDK'ları tespit eder.
- Tahmine dayalı model ismi üretmez; her çalışma zamanı ajanı için maliyet/performans dengeli yönlendirme önerir.

### AGENT 2 — Backend & Database Specialist (`backend-database-specialist`)
- Python 3.12 + FastAPI (ASGI) mimarisini `uv` (`pyproject.toml` + `uv.lock`) ile kurar.
- Supabase PostgreSQL şemasını (14 ana tablo), sürümlenmiş migration dosyalarını ve tüm kullanıcı tablolarında RLS politikalarını tasarlar.
- Sunucu tarafı Supabase Auth JWT doğrulamasını ve sahiplik kontrollerini uygular.
- Pydantic v2 veri modellerini ve standart hata gövdesini (`{ error: { code, message, request_id, details } }`) oluşturur.
- Tüm finansal matematiği deterministik **Finance Engine** içinde `BIGINT` (`amount_minor`) + Python `Decimal` ile yazar.

### AGENT 3 — Multi-Agent AI Engineer (`multi-agent-ai-engineer`)
- LangGraph tabanlı orkestratör ve tip güvenli `AnalysisState` yapısını geliştirir.
- Prompt Manager ile sürümlenmiş prompt modüllerini (`base`, `extraction`, `categorization`, `analysis`, `risk`, `savings`, `critic`, `report`) yönetir.
- Sağlayıcıdan bağımsız `LLMProvider` adaptörünü (OpenAI Responses API, Google `google-genai`, Anthropic Messages API) oluşturur.
- 7 çalışma zamanı finans ajanını, checkpointing (`langgraph-checkpoint-postgres`), retry, idempotency, token/maliyet telemetrisi ve prompt injection savunmasıyla geliştirir.

### AGENT 4 — Frontend & UI/UX Specialist (`frontend-ui-ux-specialist`)
- Next.js App Router + React + TypeScript (`strict: true`) + Tailwind CSS v4 + shadcn/ui + React Hook Form + Zod + Recharts mimarisini kurar.
- `@supabase/ssr` ile çerez tabanlı SSR oturum yönetimini (server/browser client ayrı) uygular.
- Türkçe öncelikli, erişilebilir ve mobil uyumlu fintech arayüzünü (Landing, Auth, Dashboard, AI Asistan, Analiz Sonucu, İşlemler/CSV, Bütçe & Hedefler, Raporlar, Ayarlar) geliştirir.
- Loading, empty, error ve success durumlarını ve Türkçe sayı/para biçimlendirmesini eksiksiz uygular.

### AGENT 5 — DevOps & Security Engineer (`devops-security-engineer`)
- GitHub repo yapısı, `pnpm` workspace hijyeni ve CI/CD iş akışlarını (lint, type-check, test, secret scan) kurar.
- Vercel dağıtım mimarisini (Fluid Compute, Python ASGI runtime, Vercel Services / Workflows değerlendirmesi) hazırlar.
- Ortam değişkeni ayrımını (`NEXT_PUBLIC_` vs server-only secrets) ve API anahtar rotasyon prosedürünü yönetir.
- Supabase RLS, IDOR, CORS, CSP, CSRF, rate limit, dosya boyutu/tipi ve signed URL güvenliğini denetler.
- Sentry PII maskeleme stratejisini ve KVKK/veri gizliliği dokümantasyonunu (hukuk uzmanı inceleme şartıyla) hazırlar.

### AGENT 6 — QA & Test Engineer (`qa-test-engineer`)
- Pytest (Finance Engine, validator, parser, adapter hata senaryoları, FastAPI entegrasyon), Vitest ve Playwright E2E test altyapılarını kurar.
- Kişisel veri içermeyen en az 50 sentetik Türkçe finans örneğinden oluşan agent evaluation veri setini oluşturur.
- RLS çapraz kullanıcı izolasyonu, IDOR, prompt injection, CSV formül enjeksiyonu, bozuk JSON ve timeout testlerini koşar.
- Test sonuçlarını kök neden analizi ve düzeltme önerileriyle AGENT 0'a raporlar.

---

## 3. Uygulama İçi Çalışma Zamanı Ajanları (Runtime LangGraph Agents)

Ürün çalışırken kullanıcının doğal dil finansal girdisi aşağıdaki kontrollü graf üzerinden işlenir (geliştirme ekibi ajanlarından tamamen ayrıdır):

| Runtime Bileşen | Tür | Görev |
| :--- | :--- | :--- |
| **Agent 0 — Orchestrator / Controller** | LangGraph Kontrol | `AnalysisState` akışını, retry/checkpoint, iptal ve kullanıcı onayı (`needs_input`) duraklamalarını yönetir |
| **Agent 1 — Intake & Extraction** | LLM Ajanı | Serbest metinden işlem, tutar, para birimi, tarih, belirsizlik ve tekrar adaylarını çıkarır |
| **Agent 2 — Categorization** | LLM Ajanı | İşlemleri standart kategori sözlüğüne ve confidence skoruna göre sınıflandırır |
| **Finance Engine** | **Deterministik Kod (LLM Değil)** | Gelir, gider, net nakit akışı, kategori oranları, bütçe sapması, tasarruf oranı, hedef/borç hesaplarını `Decimal` / minor-unit integer ile hesaplar |
| **Agent 3 — Financial Analysis** | LLM Ajanı | Finance Engine metriklerini yorumlar; önceki dönem verisi yoksa trend uydurmaz |
| **Agent 4 — Risk & Anomaly** | LLM Ajanı + Kural Motoru | Kanıta dayalı riskleri (`info`/`low`/`medium`/`high`), tekrarları ve bütçe sapmalarını işaretler |
| **Agent 5 — Savings Coach** | LLM Ajanı | Zorunlu giderleri koruyan, ölçülebilir ve hedef odaklı tasarruf aksiyonları üretir |
| **Agent 6 — Critic / QA** | LLM Ajanı + Şema Kontrolü | Sayısal tutarlılık, veri dışı varsayım, tavsiye sınırı ve JSON şemasını denetler (`approved` / `needs_revision` / `needs_user_clarification`) |
| **Agent 7 — Report Builder** | Şablon + LLM Özet | Sayısal tablolar/grafikler deterministik şablondan; kısa açıklama metni LLM'den üretilir (private Supabase Storage PDF) |

---

## 4. Zorunlu Çoklu Ajan Çalışma Kuralları (10 İlke)

1. **Bağımsız Analiz:** Her ajan kendisine atanan görevi ve kabul kriterlerini önce kendi bağlamında analiz eder.
2. **Dizin ve Dosya Sahipliği:** Hiçbir ajan başka bir ajanın sahip olduğu dosyaları AGENT 0 koordinasyonu olmadan değiştirmez.
3. **Eş Zamanlı Düzenleme Yasağı:** İki ajan aynı dosya üzerinde eş zamanlı çalışamaz.
4. **Önce Sözleşme (Contract-First):** Frontend, backend ve agent katmanları arasında paylaşılan Pydantic / OpenAPI / JSON Schema / TypeScript tipleri kodlamadan önce sabitlenir.
5. **Yapılandırılmış Raporlama:** Her ajan yaptığı değişiklikleri, çalıştırdığı kontrolleri, test çıktılarını ve açık riskleri AGENT 0'a raporlar.
6. **Orkestratör Entegrasyonu:** Tüm çıktılar AGENT 0 tarafından birleştirilir ve mimari bütünlük açısından denetlenir.
7. **Test Geçmeden Tamamlandı Sayılmaz:** Lint, type-check ve ilgili testlerden geçmeyen hiçbir görev veya faz tamamlanmış kabul edilmez.
8. **Minimal Bağımlılık:** Gereksiz paket, çerçeve, servis veya mikroservis eklenmez (`uv` dışında ikinci Python paket yöneticisi kullanılmaz, Streamlit eklenmez).
9. **Sıfır İstemci Sızıntısı:** API anahtarları, `SUPABASE_SECRET_KEY`, `SUPABASE_SERVICE_ROLE_KEY` ve `API_INTERNAL_SECRET` hiçbir zaman frontend koduna veya `NEXT_PUBLIC_` değişkenlerine yazılmaz.
10. **Finansal Veri ve Gizlilik Disiplini:** Kullanıcı finansal verileri, ham metinleri veya kimlik bilgileri loglara, Sentry'ye ya da gereksiz üçüncü taraf servislere açık metin olarak gönderilmez.

---

## 5. Faz Kapısı (Phase Gate) Protokolü

Her fazda şu döngü uygulanır:
1. AGENT 0 mevcut repo durumunu, faz kapsamını ve bağımlılıkları doğrular.
2. İlgili uzman ajan(lar)a net dosya sınırlarıyla görev dağıtır; çakışmayan görevler paralel yürütülür.
3. Çıktılar birleştirilir; AGENT 6 testleri ve AGENT 5 güvenlik kontrolleri çalıştırılır.
4. `STATUS.md` güncellenir; tamamlanan ve tamamlanmayan/bloke işler açıkça listelenir.
5. AGENT 0 faz raporunu kullanıcıya sunar ve **durur**. Kullanıcı onayı olmadan bir sonraki faza geçilmez.
