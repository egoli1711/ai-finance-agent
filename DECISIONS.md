# DECISIONS.md — Teknik Karar Kayıtları (ADR)

> **Proje:** AI Finance Agent  
> **Durum:** FAZ 0 Temel Mimari Kararları (Kullanıcı Onayı Bekleniyor)  
> **Tarih:** 26 Aralık 2026

Bu dosya mimari ve teknik kararların tek doğruluk kaynağıdır. Yeni kararlar sıralı ADR numarasıyla eklenir; yürürlükten kalkan kararlar silinmez, `Superseded` olarak işaretlenir.

---

## ADR-001 — Monorepo Yapısı ve Paket Yöneticisi (`pnpm` Workspace)
- **Tarih:** 26 Aralık 2026 · **Durum:** Önerildi (FAZ 0)
- **Bağlam:** Next.js frontend, Python FastAPI backend, paylaşılan sözleşmeler ve Supabase migration'larının tutarlı biçimde yönetilmesi gerekiyor.
- **Karar:** `pnpm` workspace tabanlı tek monorepo (`apps/web`, `services/ai-backend`, `packages/shared-contracts`, `supabase/`, `docs/`, `.github/`).
- **Gerekçe:** Tip/şema senkronizasyonu, tek PR ile uçtan uca değişiklik ve CI/CD basitliği.
- **Etkisi / Not:** Yerel makinede `pnpm` henüz kurulu değil; FAZ 1 başında `npm.cmd` veya `corepack` üzerinden kurulacaktır.

---

## ADR-002 — Next.js App Router + Node.js Runtime (Streamlit ve Edge Reddi)
- **Tarih:** 26 Aralık 2026 · **Durum:** Önerildi (FAZ 0)
- **Bağlam:** Kaynak PDF'deki Streamlit arayüzü üretim seviyesi SaaS/fintech deneyimi, SSR auth ve SEO için yetersizdir.
- **Karar:** Next.js `16.5.1` App Router + React `19.3.1` + TypeScript (`strict`) + Tailwind CSS `4.3.5` + shadcn/ui. Çalışma zamanı olarak Vercel Fluid Compute üzerindeki varsayılan **Node.js runtime** kullanılır; legacy `runtime = 'edge'` **kullanılmaz**.
- **Gerekçe:** Next.js 16.3+ sürümlerinde `runtime = 'edge'` desteği kaldırılmıştır; Node.js tam uyumluluk, streaming ve daha yüksek limitler sunar. Node.js 20 da 1 Ekim 2026'da deprecated olduğundan `engines.node` `>=22` (önerilen `24.x`/`26.x` LTS) hedeflenir.

---

## ADR-003 — Backend Yığını: Python 3.12 + FastAPI + `uv`
- **Tarih:** 26 Aralık 2026 · **Durum:** Önerildi (FAZ 0)
- **Bağlam:** LangGraph ve finansal doğrulama ekosistemi Python tarafında olgundur; yerel makinede Python `3.12.10`, `3.13.15` ve `uv 0.13.10` yüklüdür.
- **Karar:** `services/ai-backend` için Python `3.12` (Vercel varsayılan Python sürümü), FastAPI `0.168.5` (ASGI), Pydantic `2.12.0` ve paket yöneticisi olarak yalnızca **`uv`** (`pyproject.toml` + `uv.lock`). Poetry ve pip karıştırılmaz.
- **Gerekçe:** Vercel Python runtime `uv`, `pyproject.toml` ve `uv.lock` dosyalarını sıfır yapılandırmayla yerel olarak destekler ve deterministik kilit dosyası sağlar.

---

## ADR-004 — Aşamalı Vercel + FastAPI Dağıtımı ve Workflow Yolu
- **Tarih:** 26 Aralık 2026 · **Durum:** Önerildi (FAZ 0)
- **Bağlam:** Serverless fonksiyonların süre (300 sn Hobby / 800 sn Pro GA), gövde boyutu (4.5 MB) ve paket boyutu (500 MB Python) limitleri vardır.
- **Karar:**
  1. **MVP (Seçenek A):** `apps/web` ve `services/ai-backend` aynı monorepo'dan Vercel'e dağıtılır. Başlangıçta GA kararlılığı için iki bağlı Vercel projesi veya kontrollü değerlendirmeyle **Vercel Services (Beta)** tek `vercel.json` yapısı kullanılır.
  2. **Ölçekleme (Seçenek B):** Uzun/çok adımlı veya çökme dayanıklı analizler gerektiğinde **Vercel Workflow SDK (TypeScript)** (`"use workflow"` / `"use step"`) eklenerek durumsuz Python agent endpointleri adım adım orkestre edilir.
- **Gerekçe:** İlk günden gereksiz mikroservis karmaşası eklemeden üretim ölçeğine net bir yükseltme yolu bırakır.

---

## ADR-005 — Deterministik Finance Engine (`amount_minor` + `Decimal`)
- **Tarih:** 26 Aralık 2026 · **Durum:** Önerildi (FAZ 0)
- **Bağlam:** LLM'lerin aritmetik halüsinasyonları ve binary `float` yuvarlama hataları finansal üründe kabul edilemez.
- **Karar:** Tüm parasal değerler veritabanında ve API kontratlarında integer minor unit (`amount_minor BIGINT`, örn. TRY için kuruş) + `currency CHAR(3)` olarak saklanır/taşınır. Oranlar ve ara hesaplamalar Python `Decimal` ile deterministik **Finance Engine** içinde yapılır; LLM toplam/oran hesaplamaz.

---

## ADR-006 — Sağlayıcı Bağımsız `LLMProvider` Adaptörü ve Doğrulanmış Model Seçimi
- **Tarih:** 26 Aralık 2026 · **Durum:** Güncellendi (ADR-011 ile sıfır maliyetli birincil sağlayıcıya geçildi)
- **Bağlam:** Tek bir LLM sağlayıcısına kilitlenmek maliyet, erişilebilirlik ve model deprecation riski yaratır. Ayrıca 26 Aralık 2026 doğrulamasında şartnamede geçen `gemini-4-argon` kimliğinin **deprecated** olduğu tespit edilmiştir.
- **Karar:**
  - Tüm ajanlar `LLMProvider` arayüzü üzerinden çalışır; SDK doğrudan çağrılmaz.
  - **Birincil (Ücretsiz Eğitim MVP — bkz. ADR-011):** Google AI Studio Free Tier (`google-genai==3.12.0`) — `gemini-3.8-flash`, `gemini-helium` / `gemini-4-hydrogen`, `gemini-2.5-flash-lite` (`gemini-4-argon` ve legacy `google-generativeai` **reddedildi**).
  - **İkincil / Çevrimdışı Yedek (Ücretsiz):** Yerel **Ollama** (OpenAI uyumlu endpoint) ve test/CI için **Mock Provider** (0 kota).
  - **Opsiyonel Üçüncü/Dördüncü (Ücretli — zorunlu değil):** OpenAI (`openai==3.74.1`, Responses API) ve Anthropic Claude (`anthropic==2.25.0`, Messages API) adaptör arayüzüne uyumlu bırakılır.
  - Geçersiz model ID durumunda rastgele başka modele sessiz geçiş yapılmaz; açık yapılandırma hatası verilir.
- **Detay:** [API_STRATEGY.md](./API_STRATEGY.md) ve [MODEL_MATRIX.md](./MODEL_MATRIX.md).

---

## ADR-007 — Supabase PostgreSQL + SSR Auth + Zorunlu RLS + Private Storage
- **Tarih:** 26 Aralık 2026 · **Durum:** Önerildi (FAZ 0)
- **Bağlam:** Çok kullanıcılı finansal veriler sıkı izolasyon, sürümlenmiş migration ve güvenli rapor saklama gerektirir.
- **Karar:** Supabase PostgreSQL (14 ana tablo), `@supabase/ssr` + `@supabase/supabase-js` çerez tabanlı SSR auth, tüm kullanıcı tablolarında zorunlu RLS (`auth.uid() = user_id`), publishable/secret key ayrımı ve PDF raporlar için private Supabase Storage + kısa süreli signed URL.
- **Kısıt:** `SUPABASE_SERVICE_ROLE_KEY` yalnızca zorunlu sunucu içi yönetim görevlerinde kullanılır; normal kullanıcı akışlarında RLS'yi atlamak için kesinlikle kullanılmaz.

---

## ADR-008 — Asenkron `job_id` Analiz Akışı ve LangGraph Checkpointing
- **Tarih:** 26 Aralık 2026 · **Durum:** Önerildi (FAZ 0)
- **Bağlam:** Çok ajanlı LLM zinciri (7 ajan + olası critic revizyonu ve kullanıcı netleştirme sorusu) tek senkron HTTP isteğine sığmayabilir.
- **Karar:** `POST /api/v1/analysis` işi kuyruğa alır ve `job_id` döndürür; durum ve sonuç `GET /api/v1/analysis/{job_id}` ile alınır. LangGraph state'i `langgraph-checkpoint-postgres==3.3.0` ile PostgreSQL üzerinde kalıcı tutulur; `needs_input` durumunda akış duraklatılıp `/clarifications` ile sürdürülür.

---

## ADR-009 — İki Katmanlı Model Yönlendirme Yönetişimi
- **Tarih:** 26 Aralık 2026 · **Durum:** Önerildi (FAZ 0)
- **Bağlam:** Her görev için en pahalı modeli kullanmak gereksiz maliyet üretir; geliştirme ajanları ile ürün çalışma zamanı modelleri sıkça karıştırılır.
- **Karar:** Antigravity geliştirme modelleri (`AGENT 0..6` — yüksek reasoning / `pro` / `flash`) ile çalışma zamanı API modelleri (Extraction, Analysis, Risk, Savings, Critic, Report) ayrı tablolarda yönetilir ve her ikisinde de görev karmaşıklığına göre maliyet-performans yönlendirmesi uygulanır.

---

## ADR-010 — Güvenlik, KVKK ve Finansal Sorumluluk Sınırı
- **Tarih:** 26 Aralık 2026 · **Durum:** Onaylandı (FAZ 0)
- **Karar:** MVP kapsamında banka entegrasyonu, ödeme veya yatırım/kredi tavsiyesi bulunmaz. Her AI çıktısı *"AI tarafından oluşturuldu"* ve *"finansal farkındalık/eğitim amaçlıdır"* uyarısı taşır. LLM'ye gönderilen bağlamdan PII temizlenir; log ve Sentry'de hassas finans verisi maskelenir. Türkiye'de halka açık yayından önce hukuk uzmanı ile KVKK incelemesi zorunlu kapıdır.

---

## ADR-011 — Sıfır Maliyetli (0 TL) Eğitim Mimarisi
- **Tarih:** 26 Aralık 2026 · **Durum:** Onaylandı (Kullanıcı Kısıtı)
- **Bağlam:** Proje bir eğitim projesidir; kullanıcı herhangi bir abonelik veya API ücreti ödemeden (0 TL / \$0, kredi kartı gerektirmeyen ücretsiz katmanlarla) uçtan uca çok ajanlı mimariyi kurmak ve öğrenmek istemektedir.
- **Karar:**
  - **Web / Backend Barındırma:** **Vercel Hobby (\$0)** — yalnızca kişisel/eğitim amaçlı kullanım; 100 GB bandwidth, 1M function invocation, 4 saat Active CPU, 360 GB-saat bellek, 300 sn `maxDuration`. Limit aşımında sürpriz fatura kesilmez, proje dönem sonuna kadar duraklatılır.
  - **Veritabanı / Auth / Storage:** **Supabase Free Tier (\$0)** — en fazla 2 aktif proje, 500 MB DB, 50K MAU, 1 GB Storage (dosya başı 50 MB), 5 GB egress. **Dikkat:** 7 gün hareketsizlikte proje duraklar (tek tıkla açılır); otomatik yedek yoktur (`supabase/migrations/` + `seed.sql` ile yeniden üretilebilir).
  - **Birincil LLM Sağlayıcı:** **Google AI Studio Free Tier (\$0)** (`google-genai==3.12.0` — `gemini-3.8-flash`, `gemini-helium`, `gemini-2.5-flash-lite`). **Kritik gizlilik kuralı:** Google Free Tier'da girdi/çıktılar model geliştirme için incelenebildiğinden, bu eğitim sürümünde **yalnızca sentetik/anonim finans verileri** kullanılır.
  - **Yedek / Çevrimdışı LLM:** Yerel **Ollama** (OpenAI uyumlu endpoint, \%100 ücretsiz) + test/CI için **Mock Provider** (0 kota).
  - **Ücretli Sağlayıcılar (OpenAI / Anthropic):** Varsayılan değildir; mimariyi öğretmek ve gelecekte genişletilebilir tutmak için `LLMProvider` adaptör sözleşmesinde opsiyonel bırakılır.
  - **Gözlemlenebilirlik & CI:** Ücretsiz yerel yapılandırılmış JSON loglama ve GitHub Free (Sentry Developer Free opsiyonel).
- **Sonuç:** Tüm sistem \$0 maliyetle geliştirilebilir, test edilebilir ve dağıtılabilir; üretim seviyesindeki mimari disiplin (RLS, Decimal hesaplama, Pydantic doğrulama, LangGraph, test otomasyonu) eksiksiz korunur.
