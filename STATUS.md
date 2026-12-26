# STATUS.md — Güncel Geliştirme Durumu

> **Son Güncelleme:** 26 Aralık 2026  
> **Durum:** ✅ **MVP (FAZ 0 – FAZ 17) Tamamlandı, Doğrulandı ve Teslime Hazır**  
> **Maliyet Politikası:** **0 TL / \$0 Ücretsiz Eğitim Mimarisi (ADR-011)** — Vercel Hobby (\$0), Supabase Free Tier (\$0), Google AI Studio Free Tier (\$0) + Ollama yerel yedek + test/demo için Mock Provider (0 kota).

---

## 1. Canlı Dağıtım (Vercel Hobby \$0 + Supabase Free Tier \$0)

- **Web Uygulaması (Canlı):** https://ai-finance-web-eight.vercel.app (`fra1`, Next.js `16.5.3` Fluid Compute)
  - `/api/health`: ✅ `200 OK` · `/`, `/giris`, `/kayit`: ✅ `200 OK` · `/dashboard` (oturumsuz): ✅ `307`
- **FastAPI Backend (Canlı):** https://ai-finance-backend-eight.vercel.app (`fra1`, Python `3.12` ASGI Fluid Compute)
  - `/api/v1/health`: ✅ `200 OK` (`environment: "production"`)
- **Demo Hesap (Sentetik Eğitim Verisi):** `demo@aifinans.edu.tr` / `DemoFinans2026!` (Aralık 2026: 7 işlem, 3 bütçe, 1 hedef, 1 onay)
- **Git Branch / Son Commit'ler:** `main` (`b870dea` MVP + performans iyileştirmeleri, `3bfdfdc` `.vercelignore`)

## 1.1 Canlı Supabase Free Tier Durumu

- **Proje Adı / Ref:** `ai-finance-agent` (`inyyhnhmefkkkexeslvg`)
- **Bölge:** `eu-central-1` (Frankfurt — Türkiye'ye en yakın)
- **Plan:** **Free Tier (\$0)** · **Durum:** `ACTIVE_HEALTHY`
- **Uygulanan Migration'lar:**
  1. `create_profiles_and_rls` (`public.profiles`, `private.handle_new_user()`, `public.set_updated_at()`)
  2. `create_finance_and_agent_schema` (13 tablo + 16 Türkçe sistem kategorisi seed + cross-tenant FK spoofing koruması + append-only `audit_events`)
- **Security Advisor:** **0 güvenlik uyarısı** (`{"lints": []}`)
- **Performance Advisor:** Eksik FK index / RLS initPlan uyarısı **yok** (yalnızca boş yeni tablolarda beklenen `INFO: unused_index`).
- **Canlı Rollback'li RLS Testleri:** `RLS_PROFILES_PROOF_OK` (artık veri `0`) & `RLS_ALL_FINANCE_TABLES_PROOF_OK` (`16` sistem kategorisi, artık veri `0`).

---

## 2. Final Doğrulama Özeti (26 Aralık 2026)

| Katman / Kontrol | Sonuç |
| :--- | :--- |
| Backend `uv run ruff check .` | ✅ Exit `0` (`All checks passed!`) |
| Backend `uv run ruff format --check .` | ✅ Exit `0` (`77 files already formatted`) |
| Backend `uv run mypy app tests` | ✅ Exit `0` (`Success: no issues found in 76 source files`) |
| Backend `uv run pytest -v` | ✅ Exit `0` (**148 passed in 7.12s**: `Settings(_env_file=None)` ile yerel `.env` izolasyonu düzeltildi) |
| Frontend `pnpm.cmd --filter @ai-finance/web lint` | ✅ Exit `0` |
| Frontend `pnpm.cmd --filter @ai-finance/web typecheck` | ✅ Exit `0` |
| Frontend `pnpm.cmd --filter @ai-finance/web test` | ✅ Exit `0` (**29 passed**: `dashboard-routes` 15, `auth` 11, `smoke` 3) |
| Frontend `pnpm.cmd --filter @ai-finance/web build` | ✅ Exit `0` (Next.js `16.5.3` Turbopack, 17 rota, `ƒ Proxy (Middleware)`) |
| Canlı FastAPI `:8000/api/v1/health` | ✅ HTTP `200` |
| Canlı Next.js `:3000/api/health`, `/`, `/giris`, `/kayit` | ✅ HTTP `200` |
| Canlı 6 Korumalı Rota (`/dashboard`, `/asistan`, `/islemler`, `/butce`, `/raporlar`, `/ayarlar`) | ✅ Tümü HTTP `307` → `/giris?next=...` |
| Port Temizliği (`8000`, `3000`) | ✅ Artık süreç yok |
| Güvenlik Taraması | ✅ İzlenen `.env` yok, `NEXT_PUBLIC_` secret yok, `runtime = 'edge'` yok, `middleware.ts` yok, `getSession()` yok, `streamlit` yok |
| CI/CD & Vercel Config | ✅ `.github/workflows/ci.yml` (PyYAML OK), `services/ai-backend/vercel.json` (`fra1`, `fluid: true`, `maxDuration: 300`), `apps/web/next.config.ts` CSP & güvenlik başlıkları |

---

## 3. Teslim Edilen Ana Modüller

- **Monorepo & Kontratlar:** `pnpm` workspace, `packages/shared-contracts/src/index.ts`, `.gitignore`, `.prettierrc`, `.github/workflows/ci.yml`, `README.md`, `docs/SECURITY.md`.
- **Veritabanı (`supabase/`):** 2 sürümlenmiş migration (14 tablo, tamamı RLS + en az ayrıcalık), `seed.sql`, `tests/profiles_rls_test.sql` (17 assertion), `tests/finance_rls_test.sql` (42 assertion).
- **Backend (`services/ai-backend/`):** Python `3.12` + FastAPI `0.168.5` + LangGraph `1.3.6` + `google-genai 3.12.0` + `fpdf2 2.9.0` + `pyjwt 2.15.1` — 32 `/api/v1/*` uç noktası, deterministik `Decimal` Finance Engine, 7 çalışma zamanı finans ajanı, `strip_pii`, prompt-injection savunması, CP1254/formül korumalı CSV içe aktarma, Türkçe Unicode PDF üretimi, sliding-window rate limiter.
- **Frontend (`apps/web/`):** Next.js `16.5.3` + React `19.3.1` + Tailwind v4 + shadcn/ui + Recharts `3.11.3` + `@supabase/ssr 0.12.7` — Landing, Auth (`/giris`, `/kayit`, `/sifre-sifirla`, `/sifre-yenile`), güvenli BFF proxy (`/api/v1/[...path]`) ve 6 korumalı Türkçe fintech ekranı (`/dashboard`, `/asistan`, `/islemler`, `/butce`, `/raporlar`, `/ayarlar`).

---

## 4. Kullanıcıya Bağlı İsteğe Bağlı Son Adımlar (Dış Hesaplar)

- [ ] Canlı **Gemini Free Tier** denemesi için Google AI Studio'dan (\$0, kredi kartı gerekmez) `GOOGLE_API_KEY` alıp yerel `services/ai-backend/.env` dosyasına eklemek (eklenmezse `DEFAULT_LLM_PROVIDER=mock` veya yerel Ollama ile **0 kota** çalışır).
- [ ] Supabase Dashboard > Authentication > URL Configuration içinde `http://localhost:3000/auth/callback` ve `http://localhost:3000/auth/confirm` adreslerini Redirect URLs listesine eklemek.
- [ ] İsteğe bağlı olarak ilk `git commit`, GitHub repository push ve **Vercel Hobby (\$0)** bağlantısı (`apps/web` ve `services/ai-backend`, bölge: `fra1`).

---

## 5. Bilinen İyileştirme Fırsatları (Bloke Edici Değil — Sürüm 1.1)

- **`MockLLMProvider` Türkçe çok cümleli ayrıştırma iyileştirmeleri (AGENT 6 tespiti):** Virgüllü karma cümlelerde madde bazlı `expense` varsayılanı, sayı sonrası nokta bölme (`\.(?!\d)`), `"3 ayda"` / `"bir yılda"` ekleri, `"Ek kullanıcı açıklamaları"` tekrarının temizlenip para birimi yanıtlarının önceki kalemlere uygulanması ve `"Kenara 5.000 TL ayırdım"` regex'i. *(Gerçek Gemini/Ollama modelleri etkilenmez; yalnızca çevrimdışı mock parser için UX iyileştirmesi.)*
- **Kalıcı Checkpoint:** Şu an MVP `MemorySaver`; üretimde `DATABASE_URL` ile `langgraph-checkpoint-postgres` bağlanabilir.
- **Paylaşılan Rate Limit & Private PDF Storage:** Çoklu serverless örneklerde Upstash Redis / Vercel WAF ve `reports.storage_path` üzerinden private Supabase Storage + signed URL eklenebilir.
- **KVKK:** Gerçek kullanıcılarla halka açık yayından önce hukuk uzmanı incelemesi zorunludur.

---

## 6. Faz İlerleme Tablosu

| Faz | Başlık | Durum |
| :--- | :--- | :--- |
| FAZ 0 | Proje Keşfi, Analiz, Ekip & Dokümantasyon | ✅ Tamamlandı |
| FAZ 1 | Monorepo ve Geliştirme Ortamı | ✅ Tamamlandı |
| FAZ 2 | Supabase Free Tier ve Kimlik Doğrulama | ✅ Tamamlandı (Canlı DB + RLS + Auth) |
| FAZ 3 | Finans Veri Modeli ve Manuel İşlemler | ✅ Tamamlandı (Canlı 14 tablo + RLS) |
| FAZ 4 | Deterministik Finance Engine | ✅ Tamamlandı (`37` test) |
| FAZ 5 | LLM Provider Adapter (`gemini` / `ollama` / `mock` / ops.) | ✅ Tamamlandı (`15` test) |
| FAZ 6–9 | 7 Ajanlı LangGraph Pipeline & Critic Döngüsü | ✅ Tamamlandı (`64` test / `60` eval) |
| FAZ 10 | FastAPI Servis Katmanı (`32` endpoint) | ✅ Tamamlandı (`15` entegrasyon testi) |
| FAZ 11 | Next.js 16 Türkçe Fintech UI (6 ekran + Recharts + BFF) | ✅ Tamamlandı (`29` test + build) |
| FAZ 12 | CSV İçe Aktarma (CP1254 + Formül Koruması) | ✅ Tamamlandı |
| FAZ 13 | Türkçe Unicode PDF Raporlama (`fpdf2`) | ✅ Tamamlandı |
| FAZ 14 | Güvenlik, Gizlilik, CSP, `SECURITY.md` | ✅ Tamamlandı |
| FAZ 15 | Test ve Kalite Güvence (177 otomatik test + canlı smoke) | ✅ Tamamlandı |
| FAZ 16 | Vercel Hobby Yapılandırması (`fra1`) | ✅ Yapılandırma Hazır (Deploy kullanıcı hesabında) |
| FAZ 17 | CI/CD, `README.md`, Dokümantasyon ve Teslim | ✅ Tamamlandı |
