# TASKS.md — Fazlara ve Ajanlara Göre Geliştirme Görev Listesi

> **Kaynak:** [AI_Finance_Agent_Antigravity_Proje_Plani.md](./AI_Finance_Agent_Antigravity_Proje_Plani.md) §10  
> **Durum:** ✅ **FAZ 0 – FAZ 17 Tamamlandı (Doğrulandı — Sürüm 1.0 MVP Teslime Hazır)**  
> **Maliyet:** **0 TL / \$0 Free-Tier Eğitim Mimarisi (ADR-011)**

---

## FAZ 0 — Proje Keşfi ve Teknik Kararlar (Tamamlandı ✅)

**Lider:** AGENT 0 · **Katkı:** AGENT 1, AGENT 5

### FAZ 0 Kontrol Listesi
- [x] `AI_Finance_Agent_Antigravity_Proje_Plani.md` baştan sona incelendi.
- [x] Proje klasörü ve yerel araç sürümleri (`git`, `node`, `npm.cmd`, `pnpm`, `python`, `py`, `uv`, `vercel`, `supabase`, `gh`) kontrol edildi.
- [x] Antigravity subagent ekibi (AGENT 0 + 6 uzman subagent) tanımlandı.
- [x] OpenAI, Google Gemini ve Anthropic Claude resmî model/fiyat/deprecation doğrulaması yapıldı.
- [x] npm / PyPI kararlı paket sürümleri ve Vercel/Supabase teknik kısıtları doğrulandı.
- [x] `AGENTS.md`, `ARCHITECTURE.md`, `DECISIONS.md`, `STATUS.md`, `TASKS.md`, `MODEL_MATRIX.md`, `API_STRATEGY.md`, `.env.example` oluşturuldu.
- [x] İlk mimari karar kayıtları (ADR-001..ADR-011; 0 TL eğitim mimarisi dahil) yazıldı.
- [x] `pnpm 12.31.0` yerel kurulumu tamamlandı.
- [x] Yerel `git init` çalıştırıldı (`master`).
- [x] `PROJECT_PLAN.md` kopyası oluşturuldu (orijinal korundu).
- [ ] GitHub repository bağlantısı (ilk commit öncesi kullanıcı tercihi).
- [ ] Vercel Hobby (\$0) hesabı ve proje erişiminin doğrulanması (FAZ 16 öncesi).
- [ ] Supabase Free Tier (\$0) projesi oluşturulması ve anahtarların tanımlanması (FAZ 2 öncesi).
- [ ] Google AI Studio Free Tier (\$0) `GOOGLE_API_KEY` eklenip canlı model ID ping testi (FAZ 5 öncesi; alternatif Ollama/Mock).

---

## FAZ 1 — Monorepo ve Geliştirme Ortamı (Tamamlandı ✅)

**Lider:** AGENT 5 + AGENT 0 · **Paralel İşler:** AGENT 4 (`apps/web`), AGENT 2 (`services/ai-backend`), AGENT 6 (smoke test)

| Görev | Sorumlu Ajan | Durum |
| :--- | :--- | :--- |
| `pnpm 12.31.0` kurulumu, `git init`, `PROJECT_PLAN.md`, `pnpm-workspace.yaml`, kök `package.json`, `.gitignore`, `.prettierrc`, `packages/shared-contracts/` | AGENT 5 | ✅ Tamamlandı |
| 0 TL / Ücretsiz Eğitim Mimarisi (ADR-011) doküman ve `.env.example` güncellemeleri | AGENT 0 | ✅ Tamamlandı |
| `apps/web` Next.js `16.5.3` + React `19.3.1` + TS `6.0.3` strict + Tailwind `4.3.5` + shadcn/ui + `/api/health` | AGENT 4 | ✅ Tamamlandı |
| Zod `4.6.7` + `@hookform/resolvers 7.0.29` uyumluluk testi ve lockfile sabitleme | AGENT 4 + AGENT 6 | ✅ Tamamlandı |
| `services/ai-backend` Python `3.12` + `uv` + FastAPI `0.168.5` + `GET /api/v1/health` + standart `ErrorResponse` | AGENT 2 | ✅ Tamamlandı |
| ESLint `9.39.5`, Prettier, Ruff `0.17.8`, mypy `2.5.0` yapılandırmaları | AGENT 4 + AGENT 2 | ✅ Tamamlandı |
| Pytest (4 passed), Vitest (3 passed), canlı HTTP health (200/200) ve güvenlik/kapsam denetimi | AGENT 6 | ✅ Tamamlandı |

**Kabul Kriteri:** ✅ Tüm lint, type-check, test, build, canlı `/api/health` + `/api/v1/health` ve güvenlik kontrolleri geçti. **FAZ 2 için kullanıcı onayı bekleniyor.**

---

## FAZ 2 — Supabase ve Kimlik Doğrulama
- **Lider:** AGENT 2 & AGENT 4 · **Denetim:** AGENT 5 (RLS/güvenlik), AGENT 6 (izolasyon testi)
- **Kapsam:** Supabase proje bağlantısı, `@supabase/ssr` + `@supabase/supabase-js` server/browser client ayrımı, çerez tabanlı SSR oturum, kayıt/giriş/çıkış/şifre sıfırlama ekranları, `profiles` migration, RLS etkinleştirme, dashboard route guard, 2 test kullanıcılı izolasyon testi.
- **Bağımlılık:** FAZ 1 + Supabase projesi.

## FAZ 3 — Finans Veri Modeli ve Manuel İşlemler
- **Lider:** AGENT 2 & AGENT 4 · **Denetim:** AGENT 6
- **Kapsam:** `categories`, `transactions`, `budgets`, `savings_goals` migration'ları (`amount_minor BIGINT`, `currency CHAR(3)`), tarih/para validasyonu, manuel gelir/gider ekleme-düzenleme-silme ve filtreleme ekranları, sahiplik kontrolü, sentetik `seed.sql`.
- **Bağımlılık:** FAZ 2.

## FAZ 4 — Deterministik Finance Engine
- **Lider:** AGENT 2 · **Denetim:** AGENT 6
- **Kapsam:** Toplam gelir/gider, net nakit akışı, kategori toplam/oranları, bütçe sapması, tasarruf oranı, hedefe ulaşma hesabı, borç yükü, dönem karşılaştırması; tamamı Python `Decimal` / minor-unit integer; sıfıra bölme ve boş dönem testleri.
- **Bağımlılık:** FAZ 3.

## FAZ 5 — LLM Provider Adapter
- **Lider:** AGENT 3 · **İnceleme:** AGENT 1 · **Denetim:** AGENT 5 & AGENT 6
- **Kapsam:** `LLMProvider` protokolü, OpenAI Responses API birincil adaptörü, Google `google-genai` ikincil adaptörü, (opsiyonel) Anthropic adaptörü, Pydantic v2 structured output, timeout/retry/rate limit, env tabanlı model ID, token/maliyet telemetrisi, API key yok/yanlış/limit dolu ve bozuk JSON testleri.
- **Bağımlılık:** FAZ 1 + en az 1 aktif LLM API key.

## FAZ 6 — Extraction Agent
- **Lider:** AGENT 3 · **Denetim:** AGENT 6
- **Kapsam:** Pydantic işlem şeması, extraction promptu, belirsizlik/eksik alan/approximate/duplicate tespiti, clarification üretimi, sentetik Türkçe değerlendirme örnekleri.
- **Bağımlılık:** FAZ 5.

## FAZ 7 — Categorization Agent
- **Lider:** AGENT 3 · **Denetim:** AGENT 2 & AGENT 6
- **Kapsam:** Kategori sözlüğü, categorization promptu, `category_id` + `confidence`, düşük güven için `other`/onay akışı, kalıcı kullanıcı düzeltmesi, Türkçe açıklama testleri.
- **Bağımlılık:** FAZ 3 & FAZ 6.

## FAZ 8 — LangGraph Orchestrator
- **Lider:** AGENT 3 · **Denetim:** AGENT 2 & AGENT 6
- **Kapsam:** `AnalysisState` (Pydantic v2), tüm node'lar ve conditional edge'ler (`needs_input` duraklat/devam ettir), `langgraph-checkpoint-postgres` kalıcılığı, retry/failure node'ları, idempotency, latency/trace ölçümü.
- **Bağımlılık:** FAZ 4, FAZ 6, FAZ 7.

## FAZ 9 — Risk, Savings Coach ve Critic
- **Lider:** AGENT 3 · **Denetim:** AGENT 2 & AGENT 6
- **Kapsam:** Kanıta dayalı risk kuralları/eşikleri, önceki dönem yoksa trend üretmeme kuralı, Finance Engine ile sınırlı tasarruf etki tahmini, Critic kontrol listesi (`approved`/`needs_revision`/`needs_user_clarification`), kullanıcı öneri kabul/ret/erteleme akışı.
- **Bağımlılık:** FAZ 8.

## FAZ 10 — FastAPI Servis Katmanı
- **Lider:** AGENT 2 · **Denetim:** AGENT 5 & AGENT 6
- **Kapsam:** Supabase JWT doğrulama, server-side sahiplik kontrolü, `/api/v1/analysis` (async `job_id`), `/{job_id}`, `/clarifications`, `/cancel`, rate limit, request ID, standart hata zarfı, OpenAPI/Swagger, entegrasyon testleri.
- **Bağımlılık:** FAZ 8 & FAZ 9.

## FAZ 11 — Next.js Kullanıcı Arayüzü
- **Lider:** AGENT 4 · **Denetim:** AGENT 6
- **Kapsam:** Tasarım tokenları, Landing, Auth, Dashboard kartları & Recharts grafikleri, AI Finans Asistanı, analiz ilerleme göstergesi, sonuç ekranı, işlemler/bütçe/hedef/rapor/ayarlar sayfaları, loading/empty/error/success durumları, mobil uyum ve erişilebilirlik.
- **Bağımlılık:** FAZ 2, FAZ 3, FAZ 10.

## FAZ 12 — CSV İçe Aktarma
- **Lider:** AGENT 2 & AGENT 4 · **Denetim:** AGENT 5 & AGENT 6
- **Kapsam:** Dosya boyutu/satır sınırı, parser, sütun eşleştirme, önizleme ve hatalı satır raporu, kullanıcı onaylı kayıt, duplicate kontrolü, import geçmişi, CSV formül enjeksiyonu koruması.
- **Bağımlılık:** FAZ 3 & FAZ 11.

## FAZ 13 — Raporlama ve PDF
- **Lider:** AGENT 2 & AGENT 3 · **Denetim:** AGENT 5 & AGENT 6
- **Kapsam:** Deterministik HTML/PDF şablonu (Türkçe karakter destekli), doğrulanmış veriden grafik/tablo, ayrı AI öneri bölümü ve sorumluluk reddi, private Supabase Storage yükleme, kısa süreli signed URL, sahiplik kontrolü.
- **Bağımlılık:** FAZ 9, FAZ 10, FAZ 11.

## FAZ 14 — Güvenlik ve Gizlilik
- **Lider:** AGENT 5 · **Katkı:** AGENT 2, AGENT 3, AGENT 6
- **Kapsam:** Secret scan, anahtar rotasyon prosedürü, rate limit/abuse koruması, CORS/CSP/CSRF denetimi, RLS & IDOR testleri, prompt injection testleri, PII log/Sentry maskeleme, veri dışa aktarma & hesap silme akışı, KVKK hukuk incelemesi hazırlığı.
- **Bağımlılık:** FAZ 10–13.

## FAZ 15 — Test ve Kalite Güvence
- **Lider:** AGENT 6 · **Katkı:** Tüm ajanlar (hata düzeltme)
- **Kapsam:** Unit, integration, 50+ sentetik Türkçe agent evaluation, Playwright E2E, güvenlik (RLS/IDOR/prompt & CSV injection/secret leak) ve performans (eş zamanlılık, timeout, retry) testleri; şartnamedeki 15 kritik senaryonun tamamı.
- **Bağımlılık:** FAZ 14.

## FAZ 16 — Vercel ve Production Dağıtımı
- **Lider:** AGENT 5 · **Katkı:** AGENT 2 & AGENT 4 & AGENT 6
- **Kapsam:** GitHub → Vercel bağlantısı, Preview & Production ortam değişkenleri, Supabase redirect/site URL, Python ASGI + `uv` build doğrulaması, bölge eşlemesi, `maxDuration`/bellek/paket limiti kontrolü, gerekiyorsa Vercel Workflow entegrasyonu, HTTPS/domain, Sentry, production smoke test.
- **Bağımlılık:** FAZ 15.

## FAZ 17 — GitHub, Dokümantasyon ve Teslim
- **Lider:** AGENT 0 & AGENT 5 · **Katkı:** Tüm ajanlar
- **Kapsam:** Kapsamlı `README.md`, kurulum rehberi, mimari diyagram, ekran görüntüleri, API & prompt sürüm dokümanları, güvenlik notları, güncel `.env.example`, CI pipeline, release/tag, sentetik demo verileri ve nihai teslim kontrol listesi.
- **Bağımlılık:** FAZ 16.
