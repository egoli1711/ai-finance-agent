# ARCHITECTURE.md — AI Finance Agent Sistem Mimarisi

> **Sürüm:** 1.0 (FAZ 0 Mimari Taslak)  
> **Tarih:** 26 Aralık 2026  
> **Ana Şartname:** [AI_Finance_Agent_Antigravity_Proje_Plani.md](./AI_Finance_Agent_Antigravity_Proje_Plani.md)  
> **İlgili Belgeler:** [AGENTS.md](./AGENTS.md) · [DECISIONS.md](./DECISIONS.md) · [API_STRATEGY.md](./API_STRATEGY.md) · [MODEL_MATRIX.md](./MODEL_MATRIX.md)

---

## 1. Mimari Özet ve Temel İlkeler

AI Finance Agent, kullanıcıların doğal dilde girdiği gelir, gider, borç, abonelik ve tasarruf hedefi verilerini deterministik finansal hesaplamalar ve çok ajanlı yapay zekâ iş akışıyla analiz eden bir **full-stack kişisel finans farkındalık platformudur**.

**Kesin mimari sınırlar:**
- **Chatbot değil, kontrollü iş akışı:** Her analiz adım adım izlenebilir, tip güvenli ve idempotent bir durum makinesi (`LangGraph`) üzerinden yürütülür.
- **Finansal matematik kodda:** LLM'ler asla toplam, oran, bütçe sapması veya bakiye hesaplamaz. Tüm hesaplar Python `Decimal` ve minor-unit integer (`amount_minor` `BIGINT`) ile **Finance Engine** içinde yapılır.
- **Doğrulanmış kimlik:** İstemciden gelen `user_id` alanına güvenilmez; kullanıcı kimliği yalnızca doğrulanmış Supabase JWT/SSR oturumundan türetilir.
- **Sıfır banka/ödeme işlemi (MVP):** Uygulama banka hesabına bağlanmaz, ödeme yapmaz, para transfer etmez ve yatırım/kredi tavsiyesi vermez.
- **Sıfır istemci anahtarı:** Frontend hiçbir LLM API anahtarını görmez ve sağlayıcılara doğrudan bağlanmaz.

---

## 2. Monorepo Yapısı

`pnpm` workspace (frontend/paylaşılan kontratlar) + `uv` (Python backend) tek repository altında tutulur:

```text
ai-finance-agent/
├── apps/
│   └── web/                       # Next.js 16.5.1 App Router + React 19 + TS strict (Vercel)
│       ├── app/
│       │   ├── (marketing)/       # Landing, güvenlik, SSS
│       │   ├── (auth)/            # Kayıt, giriş, şifre sıfırlama
│       │   ├── (dashboard)/       # Dashboard, AI Asistan, Analiz, İşlemler, Bütçe, Raporlar, Ayarlar
│       │   └── api/               # BFF Route Handlers (Node.js runtime — Edge kullanılmaz)
│       ├── components/            # shadcn/ui + ortak bileşenler
│       ├── features/              # Özellik bazlı modüller
│       ├── lib/
│       │   ├── supabase/          # server.ts / client.ts (@supabase/ssr ayrımı)
│       │   ├── auth/              # Oturum ve route guard yardımcıları
│       │   └── api-client/        # Backend API istemcisi (JWT iletir, LLM key içermez)
│       ├── tests/                 # Vitest + Playwright E2E
│       └── package.json
├── services/
│   └── ai-backend/                # Python 3.12 + FastAPI 0.168.5 ASGI (uv + Vercel Python runtime)
│       ├── app/
│       │   ├── api/               # /api/v1/* endpoint router'ları
│       │   ├── agents/            # 7 runtime ajan modülü
│       │   ├── workflows/         # LangGraph orkestratör & AnalysisState
│       │   ├── prompts/           # Sürümlenmiş prompt modülleri
│       │   ├── llm/               # LLMProvider arayüzü & OpenAI/Gemini/Anthropic adaptörleri
│       │   ├── finance/           # Deterministik Finance Engine (Decimal / minor-unit)
│       │   ├── schemas/           # Pydantic v2 veri sözleşmeleri
│       │   ├── repositories/      # Supabase PostgreSQL erişim katmanı
│       │   ├── security/          # JWT doğrulama, PII maskeleme, rate limit, CSV güvenliği
│       │   └── main.py            # FastAPI entrypoint
│       ├── tests/                 # Pytest + sentetik Türkçe agent evals
│       ├── pyproject.toml
│       └── uv.lock
├── packages/
│   └── shared-contracts/          # OpenAPI şeması, JSON Schema, paylaşılan TS tipleri
├── supabase/
│   ├── migrations/                # Sürümlenmiş SQL migration dosyaları
│   ├── seed.sql                   # Sentetik demo verisi (kişisel veri yok)
│   └── tests/                     # RLS çapraz kullanıcı izolasyon testleri
├── docs/
│   ├── SECURITY.md                # Güvenlik, gizlilik, KVKK ve anahtar rotasyonu
│   └── ADR/                       # Ek mimari karar kayıtları
├── .github/
│   └── workflows/                 # CI (lint, type-check, test, secret scan)
├── .env.example
├── .gitignore
├── AGENTS.md
├── ARCHITECTURE.md
├── API_STRATEGY.md
├── DECISIONS.md
├── MODEL_MATRIX.md
├── STATUS.md
├── TASKS.md
├── package.json
└── pnpm-workspace.yaml
```

---

## 3. Üst Düzey Sistem Diyagramı

```mermaid
flowchart TD
    U["Kullanıcı (Tarayıcı / Mobil)"] --> WEB["Next.js 16 App Router (Vercel Node.js Fluid Compute)"]
    WEB --> AUTH["Supabase Auth (@supabase/ssr Cookie)"]
    WEB --> BFF["Next.js BFF / FastAPI API (/api/v1/*)"]
    BFF --> VALID["JWT Doğrulama + Rate Limit + Pydantic v2"]
    VALID --> JOB["Async Analysis Job (job_id) / Vercel Workflow"]
    JOB --> ORCH["LangGraph Orchestrator (AnalysisState)"]

    ORCH --> EX["Extraction Agent"]
    EX --> CAT["Categorization Agent"]
    CAT --> CALC["Deterministic Finance Engine (Decimal / amount_minor)"]
    CALC --> AN["Financial Analysis Agent"]
    AN --> RISK["Risk & Anomaly Agent"]
    RISK --> SAVE["Savings Coach Agent"]
    SAVE --> CRIT["Critic / QA Agent"]
    CRIT --> REP["Report Builder (Deterministik Şablon + LLM Özet)"]

    ORCH --> LLM["LLMProvider Adapter"]
    LLM --> GEM["Google Gemini Free Tier (Birincil)"]
    LLM --> OLL["Ollama Yerel / Mock (Yedek)"]
    LLM --> OPT["OpenAI / Anthropic (Opsiyonel Ücretli)"]

    BFF --> DB[("Supabase PostgreSQL + RLS")]
    ORCH --> CKPT[("langgraph-checkpoint-postgres")]
    ORCH --> DB
    REP --> STORE[("Supabase Storage (Private Bucket + Signed URL)")]
    DB --> DASH["Dashboard & Recharts"]
    DASH --> U
    STORE --> U
```

---

## 4. Çalışma Zamanı LangGraph Akış Diyagramı

```mermaid
flowchart TD
    A["Kullanıcı Serbest Metni / CSV"] --> B["Input Validation + PII Strip"]
    B --> C["Orchestrator (status: running)"]
    C --> D["Extraction Agent"]
    D --> E{"Belirsiz / eksik alan var mı?"}
    E -- "Evet" --> F["Duraklat (status: needs_input) & Soru Sor"]
    F --> D
    E -- "Hayır" --> G["Categorization Agent"]
    G --> H["Finance Engine (Deterministik Hesap)"]
    H --> I["Financial Analysis Agent"]
    I --> J["Risk & Anomaly Agent"]
    J --> K["Savings Coach Agent"]
    K --> L["Critic / QA Agent"]
    L --> M{"Kalite kontrol sonucu?"}
    M -- "needs_revision (max 1 döngü)" --> N["İlgili Adımı Yeniden Çalıştır"]
    N --> L
    M -- "needs_user_clarification" --> F
    M -- "approved" --> O["Report Builder"]
    O --> P["Sonuçları Kaydet (status: completed)"]
```

**Dayanıklılık & İdempotency:**
- `POST /api/v1/analysis` uzun LLM zincirini tek HTTP yanıtında bekletmez; `analysis_jobs` kaydı açıp `job_id` döndürür (`queued`).
- Ajan durumları `langgraph-checkpoint-postgres` ile Supabase PostgreSQL'de tutulur.
- Aynı `job_id` veya idempotency key yeniden gönderildiğinde mükerrer işlem veya çift analiz üretilmez.

---

## 5. Vercel + Python FastAPI Dağıtım Mimarisi

26 Aralık 2026 itibarıyla doğrulanan Vercel platform özellikleri ve kısıtları:

| Bileşen | Çalışma Zamanı / Araç | Doğrulanan Limit ve Kurallar |
| :--- | :--- | :--- |
| **Next.js (`apps/web`)** | Node.js on Fluid Compute (`24.x` / `26.x` LTS; Node 20 deprecated 1 Ekim 2026) | `runtime = 'edge'` **Next.js 16.3+ sürümlerinde desteklenmez**; varsayılan Node.js runtime kullanılır. |
| **FastAPI (`services/ai-backend`)** | Python `3.12` ASGI (`uv` + `pyproject.toml` + `uv.lock` yerel destekli) | Standart sıkıştırılmamış paket limiti **500 MB** (Large Functions beta: **5 GB**). Request/Response gövde sınırı **4.5 MB**. Durumsuz (stateless) execution. |
| **Süre (Duration)** | Fluid Compute (Active CPU pricing) | **Vercel Hobby (\$0 — eğitim/kişisel):** 300 sn sabit tavan, 100 GB bandwidth, 1M invocation, 4 saat Active CPU, 360 GB-saat bellek (limit aşımında fatura kesmez, projeyi duraklatır). Pro/Enterprise: 800 sn GA / 1800 sn beta. |
| **Bölge (Region)** | Tek bölge pinleme | Gecikmeyi düşürmek için Vercel Function bölgesi Supabase PostgreSQL bölgesiyle aynı/en yakın seçilir. |

> **Supabase Free Tier (\$0) Sınırları (ADR-011):** En fazla **2 aktif proje**, **500 MB** veritabanı, **50.000 MAU**, **1 GB** Storage (dosya başı 50 MB), **5 GB** aylık egress. **Dikkat:** 7 gün hareketsizlikte proje duraklar (dashboard'dan tek tıkla yeniden açılır); otomatik yedek yoktur — şema `supabase/migrations/` ve sentetik `seed.sql` ile korunur.

### Aşamalı Dağıtım Stratejisi

- **Seçenek A — MVP (Başlangıç, FAZ 1–16):**
  - `apps/web` ve `services/ai-backend` aynı GitHub monorepo'sundan Vercel'e dağıtılır.
  - **Önerilen GA yolu:** Aynı monorepo'da iki bağlı Vercel projesi (`web` + `ai-backend`) veya **Vercel Services (Beta)** kullanılarak tek `vercel.json` altında atomik dağıtım ve özel service binding (`BACKEND_INTERNAL_URL`). *Not: Vercel Services şu an Beta aşamasındadır; üretim kararı FAZ 16 öncesinde doğrulanır.*
  - Kısa ve kontrollü HTTP çağrıları (`job_id` tabanlı polling) ile zaman aşımı riski minimize edilir.
- **Seçenek B — Üretim Ölçekleme (Gerektiğinde):**
  - **Vercel Workflow SDK (TypeScript)** (`"use workflow"` / `"use step"`) eklenerek çok adımlı, çökme güvenli (crash-safe), otomatik retry destekli ve süre sınırı olmayan kalıcı orkestrasyon kurulur; her step durumsuz Python agent endpointlerini çağırır.
  - Bu geçiş, yalnızca >300 sn analiz süresi veya çoklu uzun bekleme ihtiyacı ölçüldüğünde ayrı bir ADR ile yapılır.

---

## 6. Supabase Mimarisi (Veritabanı, Auth, Storage)

### 6.1 Ana Tablo Şeması (14 Tablo)
| Tablo | Görev / Kritik Tasarım Notu |
| :--- | :--- |
| `profiles` | Kullanıcı profili, varsayılan para birimi (`TRY`), saat dilimi |
| `financial_accounts` | Manuel tanımlı hesap/kasa kayıtları (banka bağlantısı yok) |
| `transactions` | `amount_minor BIGINT`, `currency CHAR(3)`, `type` enum, `is_approximate`, `source` |
| `categories` | Yönetilebilir standart ve kullanıcı kategorileri |
| `budgets` | Dönem ve kategori bazlı bütçe limitleri (`amount_minor`) |
| `savings_goals` | Tasarruf hedefleri, hedef tarih ve tutar (`amount_minor`) |
| `analysis_jobs` | Async iş kaydı (`queued`, `running`, `needs_input`, `completed`, `failed`, `cancelled`) |
| `analysis_results` | Critic doğrulamasından geçmiş yapılandırılmış sonuçlar |
| `agent_runs` | Ajan telemetrisi (`agent_name`, `model_provider`, `model_id`, `input_hash`, `latency_ms`, `token_usage`, `estimated_cost`) |
| `recommendations` | Tasarruf/aksiyon önerileri ve kullanıcı karar durumu (kabul/ret/erteleme) |
| `imports` | CSV içe aktarma geçmişi ve doğrulama özeti |
| `reports` | PDF rapor metaverisi ve private Storage yolu |
| `user_consents` | Aydınlatma/AI işleme açık rıza kayıtları (sürüm + zaman damgası) |
| `audit_events` | Güvenlik ve kritik işlem izi (secret veya ham finans metni içermez) |

### 6.2 Kimlik Doğrulama, Key Ayrımı ve RLS
- **Auth:** Next.js tarafında `@supabase/ssr` + `@supabase/supabase-js` ile çerez tabanlı SSR oturumları; `server.ts` ve `client.ts` ayrımı zorunlu.
- **Anahtar ayrımı:** İstemcide yalnızca `NEXT_PUBLIC_SUPABASE_URL` ve `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` bulunur. `SUPABASE_SECRET_KEY` ve `SUPABASE_SERVICE_ROLE_KEY` yalnızca sunucu tarafında tutulur; normal kullanıcı isteklerinde RLS'yi atlamak için **kullanılmaz**.
- **RLS:** Kullanıcıya ait **her tabloda** Row Level Security (`auth.uid() = user_id`) etkinleştirilir. CI sürecinde Kullanıcı A / Kullanıcı B izolasyon testi zorunludur.
- **Storage:** PDF raporları `private` bucket'ta saklanır; indirmeler yalnızca sahiplik kontrolü sonrası üretilen kısa süreli **signed URL** ile yapılır.
- **Migration:** Tüm şema değişiklikleri `supabase/migrations/` altında sürümlenir; üretimde kontrolsüz doğrudan SQL çalıştırılmaz.

---

## 7. API Sözleşmesi ve Hata Standardı

Ana endpoint yüzeyi (`/api/v1/*`):
- Sistem: `GET /health`
- Analiz: `POST /analysis`, `GET /analysis/{job_id}`, `POST /analysis/{job_id}/clarifications`, `POST /analysis/{job_id}/cancel`
- İşlemler: `GET /transactions`, `POST /transactions`, `PATCH /transactions/{id}`, `DELETE /transactions/{id}`
- Panel & Planlama: `GET /dashboard/summary`, `GET /budgets`, `POST /budgets`, `GET /goals`, `POST /goals`
- Raporlar: `GET /reports`, `POST /reports`, `GET /reports/{id}/download`

**Para alanı kuralı:** JSON ve veritabanı katmanında para değerleri integer minor unit (`*_minor`, örn. TRY için kuruş) olarak taşınır; UI para birimi hassasiyetine göre Türkçe biçimlendirir (`Intl.NumberFormat('tr-TR')`).

**Standart hata gövdesi:**
```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Girilen metin analiz için uygun değil.",
    "request_id": "uuid",
    "details": []
  }
}
```
Stack trace, API anahtarı, sağlayıcı ham yanıtı veya iç sistem bilgisi kullanıcıya dönülmez.

---

## 8. Güvenlik, Gizlilik ve KVKK Mimarisi

- **Prompt Injection Savunması:** Kullanıcı metni güvenilmeyen veri olarak etiketlenir; şema tabanlı mesaj ayrımı kullanılır; model çıktısı kod olarak çalıştırılmaz.
- **PII Azaltma:** İsim, e-posta, hesap/kart numarası, TC kimlik numarası gibi alanlar LLM bağlamına gönderilmez.
- **CSV / PDF Güvenliği:** Dosya boyutu ve satır sınırı, gerçek içerik tipi kontrolü, formül enjeksiyonu (`=`, `+`, `-`, `@`) sanitizasyonu ve HTML escaping zorunludur.
- **Gözlemlenebilirlik:** Sentry ve yapılandırılmış loglarda PII/secret scrubbing filtresi aktif olur.
- **Finansal Sorumluluk:** Tüm AI rapor ve önerilerinde *"AI tarafından oluşturuldu"* etiketi ile eğitim/farkındalık amaçlı olduğunu belirten sorumluluk reddi metni yer alır.
- **KVKK:** Türkiye'de halka açık kullanıma geçmeden önce veri envanteri, aydınlatma metni, yurt dışı LLM aktarımı/açık rıza şartları, saklama-imha süresi, veri dışa aktarma ve hesap silme akışları hukuk uzmanıyla onaylanmalıdır.
