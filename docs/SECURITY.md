# SECURITY.md — Güvenlik, Gizlilik ve KVKK Dokümantasyonu

> **Proje:** AI Finance Agent (0 TL / Ücretsiz Eğitim Mimarisi — ADR-011)  
> **Sorumlu Rol:** AGENT 5 (`devops-security-engineer`)  
> **Son Güncelleme:** 26 Aralık 2026  
> **İlgili Belgeler:** [ARCHITECTURE.md](../ARCHITECTURE.md) · [DECISIONS.md](../DECISIONS.md) · [API_STRATEGY.md](../API_STRATEGY.md)

---

## 1. Güvenlik İlkeleri ve Ürün Sınırları

AI Finance Agent, çok kullanıcılı kişisel finans verilerini **savunma derinliği (defense in depth)** ilkesiyle korur:

- **Sıfır banka bağlantısı ve ödeme işlemi (MVP):** Banka API'si, kart saklama veya para transferi bulunmaz.
- **Yatırım/kredi/vergi/hukuki tavsiye sınırı:** Tüm AI çıktıları *"AI tarafından oluşturuldu"* ve *"finansal farkındalık/eğitim amaçlıdır"* sorumluluk reddi taşır.
- **Doğrulanmış kimlik:** İstemci gövdesinden veya sorgu parametresinden gelen `user_id` alanına asla güvenilmez; kimlik her katmanda doğrulanmış Supabase Auth JWT üzerinden türetilir.
- **Deterministik matematik:** Toplam, oran, bütçe sapması ve hedef hesaplamaları LLM tarafından değil, Python `Decimal` ve tam sayı `amount_minor` (`BIGINT`) ile Finance Engine içinde yapılır.
- **Sıfır istemci anahtarı:** Hiçbir LLM API anahtarı, `SUPABASE_SECRET_KEY`, `SUPABASE_SERVICE_ROLE_KEY` veya `API_INTERNAL_SECRET` tarayıcı bundle'ına girmez.

---

## 2. Kimlik Doğrulama ve SSR Çerez Güvenliği (`apps/web`)

Next.js App Router katmanında `@supabase/ssr` ve `@supabase/supabase-js` ile çerez tabanlı oturum yönetimi uygulanır:

| Katman | Dosya | Doğrulama Yöntemi | Davranış |
| :--- | :--- | :--- | :--- |
| Request Proxy | `apps/web/proxy.ts` + `lib/supabase/proxy.ts` | `supabase.auth.getClaims()` | Her istekte taze server client açılır; korumalı rotalar (`/dashboard`, `/asistan`, `/islemler`, `/butce`, `/raporlar`, `/ayarlar`) doğrulanmamışsa `/giris?next=...` sayfasına yönlendirilir. |
| Server Components | `apps/web/app/(dashboard)/layout.tsx` | `supabase.auth.getUser()` | Sunucuda doğrulanmış kullanıcı nesnesi alınmadan dashboard içeriği sunulmaz. |
| Server Actions | `apps/web/app/(dashboard)/ayarlar/actions.ts` ve auth aksiyonları | `supabase.auth.getUser()` | Mutasyon öncesinde oturum doğrulanır; `user_id` istemciden alınmaz. |
| BFF Proxy | `apps/web/app/api/v1/[...path]/route.ts` | `supabase.auth.getUser()` | Yalnızca `getUser()` doğrulaması geçtikten sonra oturum çerezinden access token çıkarılıp FastAPI'ye `Authorization: Bearer` ile iletilir. |
| Çıkış İşlemi | Auth çıkış aksiyonu | `supabase.auth.signOut({ scope: "local" })` | Yalnızca aktif istemci oturumunu ve çerezlerini sonlandırır. |

**Ek SSR ve Proxy Önlemleri:**
- Sunucu yetkilendirme kararlarında **`getSession()` kesinlikle çağrılmaz** (yalnızca JSDoc uyarı yorumlarında geçer; CI `security-scan` işi gerçek çağrıları engeller).
- `proxy.ts` yönlendirmelerinde `sanitizeRedirectPath()` uygulanır (`https://`, `//`, `/\`, kodlanmış `%2f`, kontrol karakterleri ve `javascript:` şemaları engellenir — **open redirect koruması**).
- `/api/v1/[...path]` BFF proxy'si yalnızca izin verilen yol öneklerini (`ALLOWED_PREFIXES`) kabul eder; `.`, `..`, `%2f`, `\`, `:` ve geçersiz karakter içeren segmentleri `400 INVALID_PROXY_PATH` ile reddeder.
- Oturum yenileme ve yönlendirme yanıtlarında `Cache-Control: private, no-cache, no-store, must-revalidate, max-age=0` başlıkları korunur; Fluid Compute örnekleri arasında oturum sızıntısını önlemek için server client modül kapsamında önbelleklenmez.
- Legacy `runtime = 'edge'` kullanılmaz; tüm route handler'lar Vercel Fluid Compute üzerinde Node.js runtime ile çalışır.

---

## 3. Backend JWT Doğrulama (`services/ai-backend/app/security/auth.py`)

FastAPI tarafında tüm korumalı `/api/v1/*` uç noktaları `SupabaseJWTVerifier` bağımlılığını kullanır:

- **Yalnızca asimetrik algoritmalar:** `ALLOWED_JWT_ALGORITHMS = ("ES256", "RS256", "EdDSA")`. `HS256` ve `none` algoritmaları güvenlik nedeniyle kesinlikle reddedilir.
- **JWKS doğrulaması:** `{SUPABASE_URL}/auth/v1/.well-known/jwks.json` uç noktasından anahtar önbelleklemeli ve `5.0 sn` zaman aşımlı olarak çekilir (`PyJWKClient`).
- **Zorunlu claim kontrolleri:** `exp`, `sub` (geçerli UUID), `aud` (`authenticated`), `iss` (`{SUPABASE_URL}/auth/v1`) ve `role == "authenticated"`.
- **Metadata yasağı:** Kullanıcı tarafından değiştirilebilen `user_metadata` alanı yetkilendirme kararlarında asla kullanılmaz.
- **Standart hata kodları:**
  - `SUPABASE_URL` eksik veya geçersizse → **`503 Service Unavailable`** (`error.code = "AUTH_NOT_CONFIGURED"`).
  - JWKS servisine geçici olarak ulaşılamazsa → **`503 Service Unavailable`**.
  - Bearer başlığı eksik, algoritma desteklenmiyor, imza geçersiz, süre dolmuş veya claim hatalıysa → **`401 Unauthorized`** (`error.code = "UNAUTHORIZED"`, `WWW-Authenticate: Bearer`).
- **Log hijyeni:** Ham JWT, token payload'ı veya kullanıcı e-postası hiçbir koşulda loglanmaz.

---

## 4. Supabase PostgreSQL RLS ve En Az Ayrıcalık Modeli

Tüm uygulama tablolarında `supabase/migrations/` dosyaları aracılığıyla **Row Level Security (RLS)** ve **en az ayrıcalık (least privilege)** uygulanır:

- Her tabloda önce `revoke all on table public.<tablo> from public, anon, authenticated;` çalıştırılır; ardından yalnızca gereken izinler `authenticated` rolüne verilir.
- Politikalar deprecated `auth.role()` yerine `to authenticated` ve performanslı initPlan kalıbı `(select auth.uid())` kullanır.
- Tüm `UPDATE` politikalarında hem `using` hem `with check` tanımlıdır.
- **`private.handle_new_user()`** tetikleyici fonksiyonu exposed olmayan `private` şemada, `security definer` ve `set search_path = ''` ile çalışır; `execute` izni `public`, `anon` ve `authenticated` rollerinden geri alınmıştır.
- **Sıfır `service_role` bypass:** `services/ai-backend/app/repositories/store.py` içindeki `SupabaseRestRepository`, PostgREST çağrılarına kullanıcının kendi `Authorization: Bearer <user_access_token>` başlığını ve genel `apikey: <publishable_key>` değerini iletir. `SUPABASE_SERVICE_ROLE_KEY` ve `SUPABASE_SECRET_KEY` normal kullanıcı akışlarında **hiçbir zaman kullanılmaz**.

### 14 Ana Tablo Yetki ve İzolasyon Özeti

| # | Tablo | `authenticated` Yetkileri | İzolasyon / Ek Güvenlik Notu |
| :-: | :--- | :--- | :--- |
| 1 | `profiles` | `SELECT`, `UPDATE` | `id = (select auth.uid())`; `INSERT`/`DELETE` istemciye kapalı (`auth.users` trigger ve `ON DELETE CASCADE`). |
| 2 | `categories` | `SELECT`, `INSERT`, `UPDATE`, `DELETE` | Sistem kategorileri salt okunur; kullanıcı yazma/güncellemede `is_system = false` zorunlu. |
| 3 | `financial_accounts` | `SELECT`, `INSERT`, `UPDATE`, `DELETE` | `user_id = (select auth.uid())`. |
| 4 | `transactions` | `SELECT`, `INSERT`, `UPDATE`, `DELETE` | `user_id` sahipliği + `category_id` / `account_id` FK için `EXISTS (...)` ile çapraz kullanıcı spoofing engeli. |
| 5 | `budgets` | `SELECT`, `INSERT`, `UPDATE`, `DELETE` | `user_id` sahipliği + `category_id` FK için `EXISTS (...)` çapraz kullanıcı spoofing engeli. |
| 6 | `savings_goals` | `SELECT`, `INSERT`, `UPDATE`, `DELETE` | `user_id = (select auth.uid())`. |
| 7 | `analysis_jobs` | `SELECT`, `INSERT`, `UPDATE`, `DELETE` | `user_id = (select auth.uid())`. |
| 8 | `analysis_results` | `SELECT`, `INSERT`, `UPDATE`, `DELETE` | `user_id` sahipliği + bağlı `analysis_jobs` kaydı için `EXISTS (...)` sahiplik doğrulaması. |
| 9 | `agent_runs` | `SELECT`, `INSERT` *(append-only)* | `user_id` sahipliği + `analysis_jobs` sahiplik doğrulaması (`UPDATE`/`DELETE` yok). |
| 10 | `recommendations` | `SELECT`, `INSERT`, `UPDATE`, `DELETE` | `user_id` sahipliği + ilişkili FK için `EXISTS (...)` çapraz kullanıcı spoofing engeli. |
| 11 | `imports` | `SELECT`, `INSERT`, `UPDATE`, `DELETE` | `user_id = (select auth.uid())`. |
| 12 | `reports` | `SELECT`, `INSERT`, `DELETE` | Değişmez snapshot (`UPDATE` istemciye kapalı); `storage_path` private Storage için ayrılmıştır. |
| 13 | `user_consents` | `SELECT`, `INSERT` *(append-only)* | Aydınlatma/AI onay tarihçesi silinemez/değiştirilemez; yeni tercih yeni satır olarak eklenir. |
| 14 | `audit_events` | `SELECT`, `INSERT` *(append-only)* | **Tamamen append-only:** `authenticated` ve `service_role` için `UPDATE`/`DELETE` grant'i yoktur. Ham finans metni veya secret içermez. |

> **Doğrulama:** `supabase/tests/profiles_rls_test.sql` ile RLS izolasyon kuralları test edilir. Gerçek çok kullanıcılı yayına geçmeden önce tüm 14 tablo için Kullanıcı A / Kullanıcı B çapraz erişim ve FK spoofing testleri çalıştırılmalıdır.

---

## 5. HTTP Güvenlik Başlıkları, CORS, Hız Sınırı ve Platform Limitleri

### Next.js Güvenlik Başlıkları (`apps/web/next.config.ts`)

Tüm `/(.*)` yanıtlarına aşağıdaki başlıklar eklenir (`poweredByHeader: false` ile `X-Powered-By` gizlenir):

| Başlık | Değer | Amaç |
| :--- | :--- | :--- |
| `X-Content-Type-Options` | `nosniff` | MIME sniffing saldırılarını engeller. |
| `X-Frame-Options` | `DENY` | Clickjacking (iframe gömme) koruması sağlar. |
| `Referrer-Policy` | `strict-origin-when-cross-origin` | Çapraz kaynak yönlendirmelerinde tam URL/sorgu sızıntısını sınırlar. |
| `Permissions-Policy` | `camera=(), microphone=(), geolocation=()` | Gereksiz tarayıcı donanım izinlerini kapatır. |
| `Content-Security-Policy` | `default-src 'self'`; `script-src 'self' 'unsafe-inline'` *(dev ortamında `'unsafe-eval'`)*; `style-src 'self' 'unsafe-inline' https://fonts.googleapis.com`; `font-src 'self' https://fonts.gstatic.com data:`; `img-src 'self' data: blob:`; `connect-src 'self' https://*.supabase.co`; `frame-ancestors 'none'`; `base-uri 'self'`; `form-action 'self'`; `object-src 'none'` | Next.js 16 inline betik/stilleri, Google Fonts ve Supabase istemci bağlantılarıyla uyumlu XSS koruması. |

> **Not:** `upgrade-insecure-requests` yerel `http://127.0.0.1:3000` testlerini bozmamak için `next.config.ts` içine bilinçli olarak eklenmemiştir; üretimde Vercel HTTPS yönlendirmesi ve HSTS platform düzeyinde etkindir. İleride özel CSP nonce veya `Content-Security-Policy-Report-Only` geçişi planlanabilir (nonce kullanımı sayfaları dinamik hale getirir).

### FastAPI CORS, Request ID ve Hız Sınırı

- **CORS (`app/main.py`):** `CORS_ALLOWED_ORIGINS` env değişkeniyle beyaz liste uygulanır (varsayılan `http://localhost:3000`); yalnızca `GET, POST, PUT, PATCH, DELETE, OPTIONS` ve `Authorization, Content-Type, X-Request-ID` başlıklarına izin verilir.
- **Standart Hata Zarfı:** Beklenmeyen sunucu hatalarında stack trace, API anahtarı veya sağlayıcı ham yanıtı dönülmez; yalnızca `{ error: { code, message, request_id, details } }` döner.
- **Hız Sınırı (`app/security/rate_limit.py`):** Kullanıcı kimliği (veya yedek IP) bazlı bellek içi thread-safe sliding-window sınırlayıcı (`RATE_LIMIT_RPM`, varsayılan `30/dk`). Aşımda `429 Too Many Requests` ve `Retry-After` başlığı döner. *Ölçekleme notu:* Çoklu serverless örneklerde paylaşılabilir sınır için üretim ölçeğinde Upstash Redis / Vercel Firewall WAF hız kuralı eklenmelidir.

### Vercel Hobby Dağıtım ve Bölge Eşleme Kontrolü (`services/ai-backend/vercel.json`)

- **Bölge eşlemesi:** `regions: ["fra1"]` (Frankfurt) — Supabase `eu-central-1` (Frankfurt) ile aynı bölgede konumlandırılarak ağ gecikmesi minimize edilir.
- **Fluid Compute:** `fluid: true` etkindir; `memory` anahtarı `vercel.json` içinde **bilinçli olarak ayarlanmaz** (Fluid Compute bu alanı yok sayar; Hobby sabit 2 GB / 1 vCPU).
- **Platform tavanları:** Hobby `maxDuration: 300` sn, Python sıkıştırılmamış paket limiti **500 MB** (`excludeFiles` ile test ve önbellek dosyaları hariç tutulur), istek/yanıt gövdesi limiti **4.5 MB**.

---

## 6. API Anahtarı Güvenliği ve Rotasyon Prosedürü

### Ortam Değişkeni Ayrımı (`NEXT_PUBLIC_` Kuralı)

| Kapsam | İzin Verilen Değişkenler |
| :--- | :--- |
| Tarayıcıya açık (`NEXT_PUBLIC_`) | Yalnızca `NEXT_PUBLIC_APP_URL`, `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` |
| **Yalnızca sunucu tarafı (ASLA `NEXT_PUBLIC_` değil)** | `GOOGLE_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `SUPABASE_SECRET_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `DATABASE_URL`, `API_INTERNAL_SECRET`, `SENTRY_DSN` |

- `services/ai-backend/app/core/config.py` içinde tüm gizli anahtarlar `pydantic.SecretStr` ile tanımlıdır; `repr()` veya log çıktılarında düz metin görünmez.
- `.env`, `.env.local`, `.env.production`, `.env.development` ve `.env.preview` dosyaları `.gitignore` ile engellenir; yalnızca temiz `.env.example` Git'te tutulur.
- Vercel üzerinde **Production / Preview / Development** ortam değişkenleri birbirinden ayrı yönetilir; eğitim/geliştirme anahtarı ile üretim anahtarı paylaşılmaz.

### Anahtar Rotasyon Prosedürü

**Rutin rotasyon (önerilen: 90 günde bir veya ekip değişikliğinde):**
1. Sağlayıcı konsolunda yeni anahtar oluştur (Google AI Studio / Supabase / opsiyonel OpenAI·Anthropic) ve aylık harcama/kota limitlerini doğrula.
2. Önce **Preview** ortam değişkenini Vercel panelinde güncelle ve sağlık/analiz smoke testini çalıştır.
3. Ardından **Production** ortam değişkenini güncelle ve yeniden dağıt (`redeploy`).
4. Canlı doğrulama tamamlandıktan sonra eski anahtarı sağlayıcı konsolunda iptal et (`revoke`).
5. Yerel geliştirme `.env` / `.env.local` dosyalarını güncelle; rotasyon tarihini `audit` veya ekip notuna (anahtar değerini yazmadan) kaydet.

**Acil sızıntı prosedürü (şüpheli commit veya ifşa durumunda):**
1. İfşa olan anahtarı **derhal** sağlayıcı konsolunda iptal et (yeni anahtar üretmeden önce).
2. Sağlayıcı kullanım/fatura/istek günlüklerinde yetkisiz erişim izlerini kontrol et.
3. Yeni anahtar üretip Vercel ve yerel ortamlara tanımla, servisleri yeniden dağıt.
4. Sızıntı Git geçmişindeyse etkilenen commit'i `git filter-repo` ile temizle ve force-push koordinasyonu yap (eski anahtar iptal edilmeden tarihçe temizliği tek başına yeterli değildir).

---

## 7. Prompt-Injection Savunması, PII Maskeleme ve Log Hijyeni

### LLM Öncesi PII Temizleme (`app/prompts/pii.py`)

`agents/extraction.py`, ham kullanıcı metnini ve ek açıklamaları (`clarifications`) herhangi bir LLM sağlayıcısına göndermeden önce `strip_pii()` ile maskeler:

| Kategori | Maskeleme Etiketi |
| :--- | :--- |
| Türkiye IBAN (`TR...`) | `[IBAN]` |
| E-posta adresi | `[EPOSTA]` |
| Kredi/banka kartı numarası (13–19 hane) | `[KART_NO]` |
| Türkiye telefon numarası | `[TELEFON]` |
| T.C. kimlik numarası (11 hane) | `[TC_KIMLIK]` |

### Prompt-Injection Savunması

- `detect_prompt_injection()`, Türkçe karakter uyumlu case-folding ile İngilizce ve Türkçe talimat kaçırma, sistem promptu/API anahtarı sızdırma, kod çalıştırma (`eval`/`exec`/`subprocess`) ve etiket kapatma girişimlerini işaretler.
- `wrap_untrusted_user_data()`, etiket kapatma girişimlerini `[etiket_kaldirildi]` olarak nötralize edip kullanıcı metnini `<untrusted_user_data>...</untrusted_user_data>` sınırları içine alır.
- `COMMON_SYSTEM_PROMPT`, kullanıcı metninin güvenilmeyen veri olduğunu ve finansal matematiğin LLM tarafından yapılmayacağını her ajan çağrısında pekiştirir.
- Model çıktısı asla kod olarak çalıştırılmaz; tüm çıktılar sıkı Pydantic v2 şemalarından (`extra="forbid"`) geçer.

### Loglama ve Opsiyonel Sentry Maskeleme

- `redact_log_text()`, ham kullanıcı metnini `[redacted len=... pii=... hash=...]` özetine çevirir (`sha256_redacted` tek yönlü özet).
- `agent_runs` telemetrisi ham metin değil yalnızca `input_hash`, `model_provider`, `model_id`, `token_usage`, `latency_ms` ve `estimated_cost` saklar.
- Varsayılan gözlemlenebilirlik **0 TL yerel yapılandırılmış loglama**dır. Opsiyonel Sentry Developer Free etkinleştirildiğinde `send_default_pii=False` ve aşağıdaki gibi bir `before_send` scrubbing filtresi zorunludur:
  - `Authorization`, `Cookie`, `Set-Cookie`, `apikey` başlıkları silinir.
  - `raw_text`, `description`, `email`, `password`, `access_token`, `refresh_token`, `google_api_key` gibi alanlar `[FILTERED]` ile değiştirilir.
  - İstisna mesajlarına gömülü olabilecek IBAN/kart/TCKN/e-posta kalıpları `strip_pii()` ile maskelenir.

---

## 8. Google AI Studio Free Tier Gizlilik Kuralı

> **KRİTİK UYARI (ADR-011):** Google AI Studio Free Tier (\$0) kullanıldığında gönderilen prompt ve çıktılar Google tarafından **model geliştirme ve iyileştirme amacıyla insan değerlendiricilerce incelenebilir**.  
> Bu nedenle:
> - Google AI Studio Free Tier aktifken platforma **YALNIZCA sentetik, anonim ve kişisel veri içermeyen finans örnekleri** girilmelidir.
> - Gerçek ad-soyad, T.C. kimlik numarası, IBAN, kart bilgisi, gerçek banka ekstresi veya gerçek gelir/borç verisi Free Tier anahtarıyla **ASLA** analiz edilmemelidir.
> - Tamamen yerel/çevrimdışı analiz için `DEFAULT_LLM_PROVIDER=ollama` (`http://127.0.0.1:11434/v1`), otomatik test/CI için `DEFAULT_LLM_PROVIDER=mock` kullanılmalıdır.
> - Gerçek kullanıcılarla üretim yayınına geçilmesi halinde veri işleme sözleşmesi (DPA) bulunan ücretli API katmanı (veri eğitimine kapatılmış) ve hukuki onay zorunludur.

---

## 9. CSV İçe Aktarma, PDF Üretimi ve Storage Güvenliği

### CSV Güvenliği (`app/services/csv_import.py` & `app/security/sanitizer.py`)
- **Boyut ve satır sınırı:** Maksimum **2 MB** (`MAX_CSV_BYTES = 2 * 1024 * 1024`) ve maksimum **2.000 satır** (`MAX_CSV_ROWS = 2000`). Aşımda `413` / `400` döner.
- **Kodlama ve ikili dosya engeli:** `UTF-8-SIG`, `UTF-8` veya `CP1254` dışı dosyalar ve null-byte (`\x00`) içeren içerikler reddedilir.
- **Formül enjeksiyonu nötralizasyonu:** `=`, `+`, `-`, `@`, `\t`, `\r` (ve baştaki boşluklar sonrası `=`, `+`, `-`, `@`) ile başlayan hücreler `has_csv_formula_risk()` ile işaretlenir ve `neutralize_csv_cell()` ile kontrol karakterlerinden temizlenip `'` önekiyle etkisizleştirilir.
- **Önizleme + Kullanıcı onayı:** Hiçbir satır doğrudan veritabanına yazılmaz; SHA-256 içerik özetiyle mükerrerler işaretlenir ve kullanıcı `/imports/confirm` ile onaylar.

### Analiz Girdi Sınırları (`app/schemas/analysis.py`)
- `raw_text`: `3 – 20.000` karakter.
- `clarifications` / `answers`: en fazla `20` öğe.
- `idempotency_key`: en fazla `128` karakter.

### PDF Raporlama ve Private Storage Kuralı (`app/services/pdf_report.py` & `api/v1/reports.py`)
- Rapor PDF'leri HTML şablonundan değil, **`fpdf2` ile deterministik vektör PDF** olarak üretilir; HTML/script injection yüzeyi oluşmaz. İleride HTML/XML şablon üretilirse `escape_text()` (`html.escape(..., quote=True)`) zorunludur.
- Tüm raporlarda *"AI tarafından oluşturulmuştur"* etiketi ve her sayfada sorumluluk reddi alt bilgisi yer alır.
- **Mevcut MVP teslim modeli:** `GET /api/v1/reports/{report_id}/download`, doğrulanmış JWT ve RLS sahiplik kontrolü sonrası PDF baytlarını `Content-Disposition: attachment` ile doğrudan akış olarak döndürür (sunucuda kalıcı genel dosya tutulmaz).
- **Kalıcı depolama kuralı (`reports.storage_path`):** Üretilmiş PDF dosyaları Supabase Storage'a kaydedilecekse bucket mutlaka **`private` (herkese kapalı)** olmalı, kullanıcı klasör sahipliği Storage RLS politikasıyla korunmalı ve indirmeler yalnızca backend sahiplik kontrolü sonrası üretilen **kısa süreli signed URL** ile verilmelidir.

---

## 10. KVKK Uyumluluk Kontrol Listesi

> **ZORUNLU HUKUKİ UYARI:** Bu bölüm mühendislik hazırlık listesidir; **hukuki danışmanlık değildir**. Türkiye'de gerçek kullanıcı verisi işleyen halka açık bir yayına geçmeden önce **KVKK konusunda yetkili bir hukuk uzmanı (avukat) incelemesi ve onayı ZORUNLUDUR**.

### Teknik Olarak Hazır Olan Kontroller
- [x] Açık rıza / aydınlatma onay tarihçesi (`public.user_consents`, append-only; `GET/POST /api/v1/account/consents`).
- [x] Veri taşınabilirliği / dışa aktarma uç noktası (`GET /api/v1/account/export` — JSON).
- [x] Hesap ve veri silme talebi kaydı (`POST /api/v1/account/delete-request` — `audit_events` izi + `ON DELETE CASCADE` prosedürü).
- [x] Denetim izi tablosu (`public.audit_events`, append-only, ham finans verisi/secret tutmaz).
- [x] LLM öncesi temel PII maskeleme (`strip_pii`: IBAN, e-posta, kart, telefon, T.C. kimlik).
- [x] Veri izolasyonu (14 tabloda RLS + asimetrik JWT + sıfır `service_role` bypass).

### Gerçek Kullanıcılı Yayından Önce Tamamlanacak Maddeler (Hukuk Onayı Gerektirir)
- [ ] **Kişisel veri envanteri ve VERBİS** yükümlülüğünün hukuk uzmanıyla değerlendirilmesi.
- [ ] Güncel **Aydınlatma Metni** ve granüler **Açık Rıza Metni**'nin onaylanıp `user_consents.version` ile eşleştirilmesi.
- [ ] **Yurt dışına veri aktarımı (KVKK m. 9):** Supabase (`eu-central-1`), Vercel (`fra1`) ve LLM sağlayıcılarının yurt dışı sunucuları için standart sözleşme / açık rıza şartlarının sağlanması (Google Free Tier yerine DPA'lı ücretli katman veya yerel barındırma).
- [ ] **Saklama ve imha politikası:** Hangi tablonun ne kadar süre tutulacağı ve `delete-request` taleplerinin SLA içinde doğrulanıp kalıcı silineceği operasyon prosedürünün tamamlanması.
- [ ] **Veri ihlali bildirim süreci:** Kişisel veri ihlali durumunda Kurul'a ve ilgili kişilere bildirim (72 saat) runbook'u.
- [ ] **Çerez/gizlilik bildirimi** ve üçüncü taraf analitik (kullanılacaksa) onay yönetimi.

---

## 11. CI Güvenlik Kapıları (`.github/workflows/ci.yml`)

Her `push` ve `pull_request` üzerinde GitHub Actions Free Tier ile üç iş çalıştırılır:
1. **`frontend`:** Node 24 + `pnpm 12.31.0` → `install --frozen-lockfile`, `lint`, `typecheck`, `test`, `build` (sahte yer tutucu `NEXT_PUBLIC_SUPABASE_*` ile).
2. **`backend`:** Python 3.12 + `uv` → `sync --frozen`, `ruff check`, `ruff format --check`, `mypy app tests`, `pytest -v` (`DEFAULT_LLM_PROVIDER=mock`).
3. **`security-scan`:**
   - Git'te takip edilen örnek dışı `.env` dosyalarını engeller.
   - `NEXT_PUBLIC_` altında secret/LLM API anahtarı isimlerini engeller.
   - Legacy `runtime = 'edge'` tanımlarını engeller.
   - Yasak `streamlit` referanslarını engeller.
   - `apps/web/lib/supabase/`, `apps/web/app/(dashboard)/` ve `apps/web/app/api/` altında yorum dışı `getSession(` çağrılarını engeller.
