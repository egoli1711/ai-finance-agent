# AI Finance Agent — Çok Ajanlı Kişisel Finans ve Harcama Yönetim Platformu

> **0 TL / \$0 Ücretsiz Eğitim Sürümü (ADR-011)** — Next.js 16 (App Router) + FastAPI (Python 3.12, `uv`) + LangGraph (7 Ajan) + Deterministik Finance Engine (`Decimal` / `amount_minor`) + Supabase PostgreSQL RLS + Google AI Studio Free Tier / Ollama / Mock.

---

## Proje Amacı ve Yasal Sorumluluk Reddi

AI Finance Agent, kullanıcıların doğal dilde veya CSV olarak girdiği gelir, gider, borç ödemesi ve tasarruf hedefi verilerini **deterministik finansal hesaplamalar** ve **kontrollü 7 ajanlı LangGraph iş akışıyla** analiz eden bir full-stack kişisel finans farkındalık platformudur.

> **Sorumluluk Reddi:** Bu uygulama yalnızca **eğitim ve finansal farkındalık** amaçlıdır. Üretilen AI özetleri, risk sinyalleri ve tasarruf önerileri **yatırım, kredi, vergi veya hukuki tavsiye niteliği taşımaz**. MVP kapsamında banka hesabı entegrasyonu, ödeme veya para transferi yapılmaz.

---

## 0 TL / \$0 Ücretsiz Eğitim Yığını (ADR-011)

Proje hiçbir abonelik veya kredi kartı gerektirmeden geliştirilebilir, test edilebilir ve dağıtılabilir:

| Katman | Servis / Teknoloji | Maliyet | Önemli Limitler ve Notlar |
| :--- | :--- | :---: | :--- |
| **Frontend & BFF** | **Vercel Hobby** (Next.js 16.5.3, Node.js Fluid Compute) | **\$0** | Kişisel/eğitim kullanımı; 300 sn `maxDuration`, 100 GB bandwidth, 1M invocation, 4 saat Active CPU. Limit aşımında fatura kesilmez, dönem sonuna kadar duraklatılır. |
| **Backend API & AI** | **Vercel Hobby Python 3.12 ASGI** (`FastAPI` + `uv`, `fra1`) | **\$0** | 300 sn `maxDuration`, 500 MB sıkıştırılmamış bundle, 4.5 MB istek/yanıt gövdesi. |
| **Veritabanı / Auth** | **Supabase Free Tier** (PostgreSQL + RLS + Auth, `eu-central-1`) | **\$0** | 500 MB DB, 50K MAU, 1 GB Storage (dosya başı 50 MB), 5 GB egress. **Dikkat:** 7 gün hareketsizlikte proje duraklar (tek tıkla açılır); şema `supabase/migrations/` ve `seed.sql` ile korunur. |
| **Birincil LLM** | **Google AI Studio Free Tier** (`google-genai`) | **\$0** | `gemini-3.8-flash` / `gemini-helium` / `gemini-2.5-flash-lite` (`gemini-4-argon` deprecated olduğu için kullanılmaz). **Yalnızca sentetik veri girin!** |
| **Yedek / Çevrimdışı LLM** | **Ollama** (Yerel OpenAI uyumlu endpoint) | **\$0** | `http://127.0.0.1:11434/v1`, varsayılan `qwen2.5:7b` — sıfır kota, %100 yerel. |
| **Test / CI LLM** | **Mock Provider** (`DEFAULT_LLM_PROVIDER=mock`) | **\$0** | Sıfır ağ/kota maliyetiyle deterministik Pydantic uyumlu yanıtlar. |
| **CI / Kod Barındırma** | **GitHub Free** (GitHub Actions) | **\$0** | Her push/PR'da `frontend`, `backend` ve `security-scan` iş akışları. |
| **Gözlemlenebilirlik** | Yapılandırılmış JSON loglama *(Sentry Free opsiyonel)* | **\$0** | Ham finansal metin ve PII loglara yazılmaz. |

*OpenAI ve Anthropic adaptörleri mimari öğrenim amaçlı opsiyonel bırakılmıştır; varsayılan akışta gerekmez.*

---

## Sistem ve 7 Ajanlı LangGraph Mimarisi

### Üst Düzey Sistem Mimarisi

```mermaid
flowchart TD
    U["Kullanıcı (Tarayıcı / Mobil)"] --> WEB["Next.js 16 App Router (Vercel Node.js Fluid Compute)"]
    WEB --> PROXY["proxy.ts (getClaims() + Güvenlik Başlıkları)"]
    WEB --> BFF["Next.js BFF (/api/v1/[...path] — getUser())"]
    BFF --> API["FastAPI Python 3.12 ASGI (fra1, JWKS JWT + Rate Limit)"]
    API --> ORCH["LangGraph Orchestrator (AnalysisState)"]
    API --> DB[("Supabase PostgreSQL (14 Tablo + RLS, eu-central-1)")]
    API --> PDF["Deterministik fpdf2 PDF Rapor Akışı"]
    ORCH --> FE["Deterministik Finance Engine (Decimal / amount_minor)"]
    ORCH --> LLM["LLMProvider (Gemini Free / Ollama / Mock)"]
    PDF --> U
    DB --> WEB
```

### 7 Ajanlı Çalışma Zamanı LangGraph Akışı

```mermaid
flowchart TD
    IN["Serbest Metin + Ek Açıklamalar"] --> PII["strip_pii() + Prompt Injection Kontrolü"]
    PII --> EX["Agent 1: Extraction"]
    EX --> Q{"Eksik / belirsiz bilgi?"}
    Q -- "Evet" --> WAIT["Duraklat: needs_input (/clarifications)"]
    WAIT --> EX
    Q -- "Hayır" --> CAT["Agent 2: Categorization"]
    CAT --> FE["Finance Engine (0 LLM Çağrısı, int / Decimal)"]
    FE --> AN["Agent 3: Financial Analysis"]
    AN --> RISK["Agent 4: Risk & Anomaly"]
    RISK --> SAVE["Agent 5: Savings Coach"]
    SAVE --> CRIT["Agent 6: Critic / QA"]
    CRIT --> D{"Karar?"}
    D -- "needs_revision (max 1)" --> FIX["İlgili Adımı Düzelt"]
    FIX --> CRIT
    D -- "needs_user_clarification" --> WAIT
    D -- "approved" --> REP["Agent 7: Report Builder"]
    REP --> DONE["Sonuç Kaydı (completed + AI Uyarısı)"]
```

---

## Monorepo Dizin Yapısı

```text
ai-finance-agent/
├── apps/web/                         # Next.js 16.5.3 + React 19 + TS strict + Tailwind 4 + shadcn/ui
│   ├── app/
│   │   ├── (marketing)/              # Açılış sayfası
│   │   ├── (auth)/                   # /giris, /kayit, /sifre-sifirla, /sifre-yenile
│   │   ├── (dashboard)/              # /dashboard, /asistan, /islemler, /butce, /raporlar, /ayarlar
│   │   ├── auth/                     # /auth/callback, /auth/confirm
│   │   └── api/                      # /api/health ve /api/v1/[...path] BFF proxy
│   ├── components/                   # Özellik ve UI bileşenleri
│   ├── lib/                          # supabase/, auth/, finance/, api/
│   ├── proxy.ts                      # Next.js 16 oturum yenileme & rota koruması
│   ├── next.config.ts                # Güvenlik başlıkları ve CSP
│   └── tests/                        # Vitest testleri
├── services/ai-backend/              # Python 3.12 + FastAPI ASGI + uv
│   ├── app/
│   │   ├── api/v1/                   # 32 REST uç noktası (/api/v1/*)
│   │   ├── agents/                   # 7 runtime ajan modülü + AnalysisState
│   │   ├── workflows/                # LangGraph durum makinesi (graph.py)
│   │   ├── prompts/                  # Sürümlenmiş promptlar (1.0.0) + PII/injection
│   │   ├── llm/                      # LLMProvider adaptörleri (gemini, ollama, mock, openai, anthropic)
│   │   ├── finance/                  # Deterministik Finance Engine (Decimal / amount_minor)
│   │   ├── schemas/                  # Pydantic v2 sözleşmeleri
│   │   ├── repositories/             # SupabaseRestRepository (RLS uyumlu) + InMemory
│   │   ├── security/                 # JWKS JWT, rate limit, CSV/HTML/log sanitizer
│   │   └── services/                 # csv_import.py ve pdf_report.py (fpdf2)
│   ├── tests/                        # Pytest testleri
│   ├── pyproject.toml                # uv + [tool.vercel] entrypoint = "app.main:app"
│   ├── uv.lock
│   └── vercel.json                   # Vercel Hobby Python 3.12 (fra1, Fluid, 300s)
├── packages/shared-contracts/        # Paylaşılan TypeScript tipleri
├── supabase/
│   ├── migrations/                   # 14 tablo + strict RLS + least-privilege grant
│   ├── seed.sql                      # Sentetik demo verisi
│   └── tests/                        # RLS test SQL betikleri
├── docs/
│   └── SECURITY.md                   # Güvenlik, gizlilik, anahtar rotasyonu ve KVKK
├── .github/workflows/ci.yml          # GitHub Actions (frontend, backend, security-scan)
└── .env.example                      # Temiz ortam değişkeni şablonu
```

---

## Yerel Kurulum ve Çalıştırma

### Ön Koşullar

- **Node.js** `>=22` (önerilen / CI: `24.x`)
- **pnpm** `12.x` (`12.31.0` doğrulandı)
- **Python** `3.12` ve **`uv`** (`0.13.x`)
- Opsiyonel: Ücretsiz **Supabase** projesi ve **Google AI Studio** API anahtarı (veya yerel **Ollama**)

### 1. Ortam Değişkenlerini Hazırlayın

Şablon dosyasını inceleyin; **gerçek anahtarları asla Git'e eklemeyin**:

- Backend için `services/ai-backend/.env` içine (veya sistem ortam değişkeni olarak) ihtiyacınız olan değişkenleri `.env.example` dosyasından kopyalayın. Sıfır anahtarla yerel deneme için `DEFAULT_LLM_PROVIDER=mock` kullanabilirsiniz.
- Frontend için `apps/web/.env.local` içine yalnızca **tarayıcıda güvenli** üç değişkeni ekleyin:
  ```env
  NEXT_PUBLIC_APP_URL=http://localhost:3000
  NEXT_PUBLIC_SUPABASE_URL=<supabase-proje-url>
  NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=<supabase-publishable-key>
  BACKEND_BASE_URL=http://127.0.0.1:8000
  ```

### 2. Kurulum ve Çalıştırma — Windows PowerShell 5.1

> **Önemli (`pnpm 12` notu):** Windows PowerShell'de `pnpm.cmd` kullanın ve `start -p 3000` komutuna `--` eklemeyin.

```powershell
# 1) Node / Frontend bağımlılıkları
pnpm.cmd install --frozen-lockfile

# 2) Python / Backend bağımlılıkları
uv --directory services/ai-backend sync --frozen

# 3) Terminal 1 — FastAPI Backend (http://127.0.0.1:8000)
uv --directory services/ai-backend run uvicorn app.main:app --reload --port 8000

# 4) Terminal 2 — Next.js Frontend (http://localhost:3000)
pnpm.cmd --filter @ai-finance/web dev

# Üretim derlemesi ile yerel başlatma (-- olmadan!)
pnpm.cmd --filter @ai-finance/web build
pnpm.cmd --filter @ai-finance/web start -p 3000
```

### 3. Kurulum ve Çalıştırma — macOS / Linux

```bash
# 1) Bağımlılıklar
pnpm install --frozen-lockfile
uv --directory services/ai-backend sync --frozen

# 2) Terminal 1 — FastAPI Backend
uv --directory services/ai-backend run uvicorn app.main:app --reload --port 8000

# 3) Terminal 2 — Next.js Frontend
pnpm --filter @ai-finance/web dev

# Üretim derlemesi ile yerel başlatma
pnpm --filter @ai-finance/web build
pnpm --filter @ai-finance/web start -p 3000
```

### 4. Supabase Veritabanı Migration'ları

`supabase/migrations/` altındaki SQL dosyalarını sırayla (`20261226000001_...` → `20261226000002_...`) Supabase SQL Editor veya CLI ile uygulayın. İsteğe bağlı sentetik örnek veriler `supabase/seed.sql` dosyasındadır.

Sağlık kontrolleri:
- Backend: `GET http://127.0.0.1:8000/api/v1/health`
- Frontend: `GET http://localhost:3000/api/health`
- OpenAPI / Swagger: `http://127.0.0.1:8000/docs`

---

## API Uç Nokta Özeti (`/api/v1/*`)

| Grup | Metot | Yol | Açıklama |
| :--- | :---: | :--- | :--- |
| **Health** | `GET` | `/api/v1/health` | Servis sağlık kontrolü |
| **Auth** | `GET` | `/api/v1/auth/me` | Doğrulanmış aktif kullanıcı bilgisi |
| **Categories** | `GET` | `/api/v1/categories` | Kullanıcının erişebildiği sistem + özel kategoriler |
| **Transactions** | `GET` / `POST` | `/api/v1/transactions` | İşlemleri listele / yeni işlem oluştur |
| **Transactions** | `PATCH` / `DELETE` | `/api/v1/transactions/{transaction_id}` | Mevcut işlemi güncelle / sil |
| **Dashboard** | `GET` | `/api/v1/dashboard/summary` | Aylık deterministik finans özeti |
| **Budgets** | `GET` / `POST` | `/api/v1/budgets` | Bütçeleri listele / yeni limit oluştur |
| **Budgets** | `PATCH` / `DELETE` | `/api/v1/budgets/{budget_id}` | Bütçe limitini güncelle / sil |
| **Goals** | `GET` / `POST` | `/api/v1/goals` | Tasarruf hedeflerini listele / oluştur |
| **Goals** | `PATCH` / `DELETE` | `/api/v1/goals/{goal_id}` | Tasarruf hedefini güncelle / sil |
| **Analysis** | `POST` / `GET` | `/api/v1/analysis` | Çok ajanlı analizi başlat / işleri listele |
| **Analysis** | `GET` | `/api/v1/analysis/{job_id}` | Analiz işi detayı ve sonuçları |
| **Analysis** | `POST` | `/api/v1/analysis/{job_id}/clarifications` | `needs_input` işini ek açıklamalarla sürdür |
| **Analysis** | `POST` | `/api/v1/analysis/{job_id}/cancel` | Analiz işini iptal et |
| **Recommendations** | `PATCH` | `/api/v1/recommendations/{rec_id}` | Öneri karar durumunu güncelle (kabul/ret/erteleme) |
| **Imports** | `POST` | `/api/v1/imports/preview` | CSV doğrulama, formül riski ve önizleme (max 2 MB / 2.000 satır) |
| **Imports** | `POST` | `/api/v1/imports/confirm` | Seçilen geçerli CSV satırlarını içe aktar |
| **Reports** | `GET` / `POST` | `/api/v1/reports` | Raporları listele / değişmez snapshot oluştur |
| **Reports** | `GET` | `/api/v1/reports/{report_id}/download` | Türkçe Unicode PDF (`fpdf2`) indir |
| **Reports** | `DELETE` | `/api/v1/reports/{report_id}` | Rapor kaydını sil |
| **Account (KVKK)** | `GET` / `POST` | `/api/v1/account/consents` | Aydınlatma/AI onay tarihçesi listele / yeni kayıt ekle |
| **Account (KVKK)** | `GET` | `/api/v1/account/export` | Kullanıcı verilerini JSON olarak dışa aktar |
| **Account (KVKK)** | `POST` | `/api/v1/account/delete-request` | Hesap/veri silme talebini denetim izine kaydet |

*Tüm korumalı uç noktalar asimetrik Supabase JWT (`ES256`/`RS256`/`EdDSA`), hız sınırı (`RATE_LIMIT_RPM`) ve standart `{ error: { code, message, request_id, details } }` hata zarfı uygular.*

---

## 7 Çalışma Zamanı Ajanı, Prompt Sürümleri ve Finance Engine

| Bileşen | Ajan Kimliği | `PROMPT_VERSION` | Tür | Görev |
| :--- | :--- | :---: | :--- | :--- |
| **Finance Engine** | — | — | **Deterministik Kod (`Decimal` / `amount_minor`)** | Gelir, gider, borç, tasarruf, net nakit akışı, kategori oranları, bütçe sapması ve hedef hesabı (**0 LLM çağrısı**). |
| **Agent 1** | `extraction` | `1.0.0` | LLM Ajanı | `strip_pii()` sonrası serbest metinden işlem, tutar, tarih, belirsizlik ve netleştirme soruları çıkarır. |
| **Agent 2** | `categorization` | `1.0.0` | LLM Ajanı | İşlemleri 16 standart Türkçe kategoriye güven skoruyla (`confidence`) eşler. |
| **Agent 3** | `analysis` | `1.0.0` | LLM Ajanı | Finance Engine metriklerini yorumlar; önceki dönem yoksa trend uydurmaz. |
| **Agent 4** | `risk` | `1.0.0` | LLM Ajanı + Kural | Kanıta dayalı risk ve dikkat sinyallerini (`info`/`low`/`medium`/`high`) işaretler. |
| **Agent 5** | `savings` | `1.0.0` | LLM Ajanı | Ölçülebilir ve hedef bağlantılı tasarruf farkındalık önerileri üretir. |
| **Agent 6** | `critic` | `1.0.0` | LLM Ajanı + Kontrol | Sayısal tutarlılık, tavsiye sınırı ve şema denetimi (`approved` / `needs_revision` max 1 döngü / `needs_user_clarification`). |
| **Agent 7** | `report` | `1.0.0` | Şablon + LLM Özet | Sorumluluk reddi içeren yönetici özeti üretir; tablolar ve rakamlar deterministiktir. |

*Ortak sistem promptu (`app/prompts/base.py`) sürümü: `1.0.0`.*

---

## Test, Kalite Kontrol ve CI

GitHub Actions (`.github/workflows/ci.yml`), `main` ve `master` dallarındaki her `push` ve `pull_request` için üç iş çalıştırır: `frontend`, `backend` ve `security-scan`.

Yerelde aynı kontrolleri çalıştırmak için:

```powershell
# Frontend (Windows PowerShell — macOS/Linux için pnpm kullanın)
pnpm.cmd --filter @ai-finance/web lint
pnpm.cmd --filter @ai-finance/web typecheck
pnpm.cmd --filter @ai-finance/web test
pnpm.cmd --filter @ai-finance/web build

# Backend
uv --directory services/ai-backend run ruff check .
uv --directory services/ai-backend run ruff format --check .
uv --directory services/ai-backend run mypy app tests
uv --directory services/ai-backend run pytest -v
```

---

## Güvenlik, KVKK ve Sentetik Veri Hatırlatması

- **Sentetik veri zorunluluğu (Free Tier):** Google AI Studio Free Tier kullanılırken **yalnızca sentetik/anonim finans verisi** girin; gerçek kişisel/banka bilgisi kullanmayın.
- **Gizli anahtarlar:** `.env`, `.env.local` veya gerçek API anahtarlarını Git'e eklemeyin; `NEXT_PUBLIC_` altına yalnızca `APP_URL`, `SUPABASE_URL` ve `SUPABASE_PUBLISHABLE_KEY` yazılır.
- **KVKK:** Türkiye'de gerçek kullanıcılı/halka açık yayından önce **yetkili hukuk uzmanı (avukat) incelemesi zorunludur**. Ayrıntılar, RLS matrisi ve anahtar rotasyonu için [docs/SECURITY.md](./docs/SECURITY.md) dosyasına bakın.

---

## Vercel Dağıtım Notları

- `apps/web` ve `services/ai-backend` aynı monorepo'dan Vercel Hobby (`$0`) üzerinde iki ayrı proje veya bağlı servis olarak dağıtılabilir.
- `services/ai-backend/vercel.json`, Python 3.12 ASGI giriş noktasını (`pyproject.toml` → `app.main:app`), Supabase `eu-central-1` ile eşleşen **`fra1` (Frankfurt)** bölgesini, **`fluid: true`** modunu ve Hobby **`maxDuration: 300`** sn limitini tanımlar (`memory` alanı Fluid Compute altında ayarlanmaz).
- Güvenlik başlıkları ve CSP `apps/web/next.config.ts` içinde tanımlıdır.

---

## Proje Dokümantasyonu

- [AGENTS.md](./AGENTS.md) — Geliştirme ekibi ve çalışma zamanı ajan rolleri
- [ARCHITECTURE.md](./ARCHITECTURE.md) — Sistem ve veri mimarisi
- [DECISIONS.md](./DECISIONS.md) — Mimari Karar Kayıtları (ADR-001..ADR-011)
- [API_STRATEGY.md](./API_STRATEGY.md) — LLM sağlayıcı, SDK ve kota stratejisi
- [MODEL_MATRIX.md](./MODEL_MATRIX.md) — Geliştirme ve çalışma zamanı model eşleştirmesi
- [STATUS.md](./STATUS.md) — Güncel geliştirme durumu
- [TASKS.md](./TASKS.md) — Faz bazlı görev listesi
- [docs/SECURITY.md](./docs/SECURITY.md) — Güvenlik, RLS, anahtar rotasyonu ve KVKK
