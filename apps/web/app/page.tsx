import Link from "next/link";
import {
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  Clock3,
  Cpu,
  Database,
  Layers,
  Lock,
  LogIn,
  Server,
  ShieldCheck,
  UserPlus,
  Wallet,
} from "lucide-react";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { cn, formatMinorCurrency } from "@/lib/utils";

const ARCHITECTURE_TIERS = [
  {
    title: "Vercel Hobby",
    badge: "0 TL / Ay",
    description:
      "Next.js App Router ön yüzü ve BFF rotaları varsayılan Node.js çalışma zamanında (Fluid Compute) barındırılır; eski Edge runtime kullanılmaz.",
    detail: "App Router · Node.js Runtime · Turbopack",
    icon: Server,
  },
  {
    title: "Supabase Free Tier",
    badge: "0 TL / Ay",
    description:
      "PostgreSQL veritabanı, satır düzeyi güvenlik (RLS) ve çerez tabanlı @supabase/ssr oturum yönetimi Faz 2'de devreye alınacaktır.",
    detail: "PostgreSQL · RLS İzolasyonu · Auth SSR",
    icon: Database,
  },
  {
    title: "Google AI Studio + Yerel Ollama",
    badge: "0 TL Kota",
    description:
      "Birincil ücretsiz LLM sağlayıcısı Google AI Studio Free Tier (yalnızca sentetik veri), çevrimdışı yedek yerel Ollama ve sıfır kota mock test modudur.",
    detail: "gemini → ollama yedek → mock test",
    icon: Cpu,
  },
] as const;

const READINESS_ITEMS = [
  {
    title: "Ön Yüz İskeleti",
    status: "Hazır",
    ready: true,
    description:
      "Next.js App Router, React, TypeScript (strict + noUncheckedIndexedAccess), Tailwind CSS v4 ve erişilebilir shadcn/ui temel bileşenleri kuruldu.",
    icon: Layers,
  },
  {
    title: "Sağlık Kontrolü Uç Noktası",
    status: "Hazır",
    ready: true,
    description:
      "GET /api/health uç noktası varsayılan Node.js çalışma zamanında tipli HealthResponse döner ve Cache-Control: no-store başlığı uygular.",
    icon: CheckCircle2,
  },
  {
    title: "Ortak Sözleşmeler & Biçimlendirme",
    status: "Hazır",
    ready: true,
    description:
      "@ai-finance/shared-contracts tipleri bağlandı; tamsayı minor-unit değerler (kuruş/sent) tr-TR biçiminde kayıpsız gösterilir.",
    icon: Wallet,
  },
  {
    title: "İstemci Güvenlik Sınırları",
    status: "Aktif Koruma",
    ready: true,
    description:
      "LLM API anahtarları ve gizli sunucu anahtarları ön yüze taşınmaz; tarayıcı doğrudan LLM sağlayıcılarını asla çağırmaz.",
    icon: Lock,
  },
  {
    title: "Kimlik Doğrulama & Veritabanı Şeması",
    status: "Planlandı (Faz 2)",
    ready: false,
    description:
      "@supabase/ssr sunucu/tarayıcı ayrımı, migration dosyaları ve tüm kullanıcı tablolarında RLS izolasyonu bir sonraki fazda eklenecektir.",
    icon: ShieldCheck,
  },
  {
    title: "Çok Ajanlı Finans Akışı & Finance Engine",
    status: "Planlandı (Faz 3+)",
    ready: false,
    description:
      "Deterministik Decimal hesaplamalar ve LangGraph tabanlı 7 çalışma zamanı ajanı yalnızca Python FastAPI arka ucunda çalışacaktır.",
    icon: Clock3,
  },
] as const;

const SYNTHETIC_FORMAT_SAMPLE_MINOR = 125050;

export default function HomePage() {
  const formattedSample = formatMinorCurrency(SYNTHETIC_FORMAT_SAMPLE_MINOR, "TRY");

  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-10 border-b border-border/80 bg-card/90 backdrop-blur-sm">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3 sm:px-6 lg:px-8">
          <div className="flex items-center gap-3">
            <div
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground shadow-xs"
              aria-hidden="true"
            >
              <Wallet className="h-5 w-5" />
            </div>
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold tracking-tight text-foreground sm:text-base">
                AI Finance Agent
              </p>
              <p className="truncate text-xs text-muted-foreground">
                Kişisel Finans ve Harcama Yönetimi
              </p>
            </div>
          </div>

          <nav aria-label="Ana gezinme" className="flex items-center gap-2">
            <span className="hidden items-center rounded-full border border-accent/25 bg-accent/10 px-2.5 py-1 text-xs font-medium text-accent md:inline-flex">
              Faz 2 · Auth &amp; RLS
            </span>
            <Link
              href="/giris"
              className={cn(buttonVariants({ variant: "ghost", size: "sm" }), "font-medium")}
            >
              Giriş Yap
            </Link>
            <Link
              href="/kayit"
              className={cn(buttonVariants({ variant: "accent", size: "sm" }), "font-medium")}
            >
              Kayıt Ol
            </Link>
            <Link
              href="/dashboard"
              className={cn(
                buttonVariants({ variant: "outline", size: "sm" }),
                "hidden font-medium sm:inline-flex",
              )}
            >
              Kontrol Paneli
            </Link>
          </nav>
        </div>
      </header>

      <main id="main-content" className="flex-1">
        <section
          aria-labelledby="hero-heading"
          className="border-b border-slate-800 bg-primary text-primary-foreground"
        >
          <div className="mx-auto max-w-6xl px-4 py-14 sm:px-6 sm:py-20 lg:px-8">
            <div className="max-w-3xl space-y-6">
              <div className="inline-flex items-center gap-2 rounded-full border border-slate-700 bg-slate-900/80 px-3 py-1 text-xs font-medium text-sky-300">
                <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                <span>0 TL / Ücretsiz Eğitim Mimarisi</span>
              </div>

              <h1
                id="hero-heading"
                className="text-3xl font-bold tracking-tight text-white sm:text-4xl lg:text-5xl"
              >
                Deterministik Finans ve Çok Ajanlı Analiz için Güvenli Temel
              </h1>

              <p className="text-base leading-relaxed text-slate-300 sm:text-lg">
                AI Finance Agent, tüm parasal hesaplamaları sunucu tarafındaki tamsayı minor-unit
                (kuruş/sent) ve Decimal tabanlı Finance Engine üzerinde tutan, yapay zekâyı yalnızca
                çıkarım, sınıflandırma ve açıklama katmanında kullanan Türkçe öncelikli eğitim
                platformudur.
              </p>

              <div className="flex flex-wrap items-center gap-3 pt-2">
                <Link
                  href="/kayit"
                  className={cn(buttonVariants({ variant: "accent", size: "lg" }), "font-semibold")}
                >
                  <UserPlus className="h-4 w-4" aria-hidden="true" />
                  Ücretsiz Başla
                </Link>

                <Link
                  href="/giris"
                  className={cn(
                    buttonVariants({ variant: "outline", size: "lg" }),
                    "border-slate-600 bg-slate-900/70 font-semibold text-white hover:bg-slate-800 hover:text-white",
                  )}
                >
                  <LogIn className="h-4 w-4" aria-hidden="true" />
                  Giriş Yap
                </Link>

                <Link
                  href="/dashboard"
                  className={cn(
                    buttonVariants({ variant: "ghost", size: "lg" }),
                    "font-semibold text-sky-200 hover:bg-slate-800 hover:text-white",
                  )}
                >
                  Kontrol Paneli
                </Link>

                <a
                  href="/api/health"
                  className={cn(
                    buttonVariants({ variant: "ghost", size: "lg" }),
                    "font-medium text-slate-300 hover:bg-slate-800 hover:text-white",
                  )}
                >
                  Sistem Sağlığı
                  <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
                </a>
              </div>

              <div className="pt-1">
                <div className="inline-flex items-center gap-2 rounded-md border border-slate-700 bg-slate-900/70 px-3.5 py-2 text-xs text-slate-200 sm:text-sm">
                  <span className="text-slate-400">Sentetik biçimlendirme testi:</span>
                  <span className="font-semibold text-white tabular-nums">{formattedSample}</span>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section
          aria-labelledby="architecture-heading"
          className="mx-auto max-w-6xl px-4 py-12 sm:px-6 lg:px-8"
        >
          <div className="mb-8 max-w-2xl space-y-2">
            <h2
              id="architecture-heading"
              className="text-2xl font-bold tracking-tight text-foreground"
            >
              0 TL / Ücretsiz Eğitim Mimarisi
            </h2>
            <p className="text-sm leading-relaxed text-muted-foreground sm:text-base">
              Proje; kredi kartı veya ücretli abonelik gerektirmeyen ücretsiz katman servisler ve
              çevrimdışı yerel model desteği üzerine kurulmuştur.
            </p>
          </div>

          <div className="grid grid-cols-1 gap-6 md:grid-cols-3">
            {ARCHITECTURE_TIERS.map((tier) => {
              const Icon = tier.icon;
              return (
                <Card
                  key={tier.title}
                  className="flex h-full flex-col transition-shadow hover:shadow-sm"
                >
                  <CardHeader>
                    <div className="mb-2 flex items-center justify-between gap-2">
                      <div
                        className="flex h-10 w-10 items-center justify-center rounded-lg bg-accent/10 text-accent"
                        aria-hidden="true"
                      >
                        <Icon className="h-5 w-5" />
                      </div>
                      <span className="rounded-full bg-success-surface px-2.5 py-1 text-xs font-semibold text-success">
                        {tier.badge}
                      </span>
                    </div>
                    <CardTitle>{tier.title}</CardTitle>
                    <CardDescription>{tier.description}</CardDescription>
                  </CardHeader>
                  <CardContent className="mt-auto pt-0">
                    <p className="rounded-md bg-muted px-3 py-2 text-xs font-medium text-foreground">
                      {tier.detail}
                    </p>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        </section>

        <section
          aria-labelledby="readiness-heading"
          className="border-y border-border/80 bg-white/70"
        >
          <div className="mx-auto max-w-6xl px-4 py-12 sm:px-6 lg:px-8">
            <div className="mb-8 max-w-2xl space-y-2">
              <h2
                id="readiness-heading"
                className="text-2xl font-bold tracking-tight text-foreground"
              >
                Faz 1 Hazırlık Durumu
              </h2>
              <p className="text-sm leading-relaxed text-muted-foreground sm:text-base">
                Bu ekran yalnızca temel ön yüz kurulumunu doğrular; gerçek veya hesaplanmış finansal
                toplam gösterilmez.
              </p>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {READINESS_ITEMS.map((item) => {
                const Icon = item.icon;
                return (
                  <Card key={item.title} className="h-full">
                    <CardHeader className="pb-3">
                      <div className="mb-1 flex items-center justify-between gap-2">
                        <Icon
                          className={cn(
                            "h-5 w-5 shrink-0",
                            item.ready ? "text-accent" : "text-muted-foreground",
                          )}
                          aria-hidden="true"
                        />
                        <span
                          className={cn(
                            "rounded-full px-2.5 py-0.5 text-xs font-medium",
                            item.ready
                              ? "bg-success-surface text-success"
                              : "bg-muted text-muted-foreground",
                          )}
                        >
                          {item.status}
                        </span>
                      </div>
                      <CardTitle className="text-base">{item.title}</CardTitle>
                    </CardHeader>
                    <CardContent>
                      <p className="text-sm leading-relaxed text-muted-foreground">
                        {item.description}
                      </p>
                    </CardContent>
                  </Card>
                );
              })}
            </div>
          </div>
        </section>

        <section
          aria-labelledby="disclaimer-heading"
          className="mx-auto max-w-6xl px-4 py-12 sm:px-6 lg:px-8"
        >
          <div
            role="note"
            aria-label="Finansal tavsiye feragatnamesi ve sentetik veri uyarısı"
            className="rounded-xl border border-warning-border bg-warning-surface p-6 text-warning shadow-xs"
          >
            <div className="flex flex-col gap-4 sm:flex-row sm:items-start">
              <div
                className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-amber-100 text-warning"
                aria-hidden="true"
              >
                <AlertTriangle className="h-5 w-5" />
              </div>
              <div className="space-y-2">
                <h2 id="disclaimer-heading" className="text-base font-semibold sm:text-lg">
                  Önemli Bilgilendirme: Finansal Tavsiye Değildir ve Sentetik Veri Kullanımı
                </h2>
                <ul className="list-disc space-y-1.5 pl-5 text-sm leading-relaxed">
                  <li>
                    <strong>Yatırım tavsiyesi değildir:</strong> Bu uygulama yalnızca eğitim, bütçe
                    farkındalığı ve yazılım mimarisi geliştirme amaçlıdır; lisanslı yatırım, vergi
                    veya hukuk danışmanlığı sunmaz.
                  </li>
                  <li>
                    <strong>Sentetik ve anonim veri zorunluluğu:</strong> Google AI Studio Free Tier
                    kullanırken gerçek banka hesap numarası, IBAN, kart bilgisi, T.C. kimlik
                    numarası veya kişisel finansal belgeler yüklemeyin.
                  </li>
                  <li>
                    <strong>İnsan onayı ve şeffaflık:</strong> İlerleyen fazlarda yapay zekâ
                    tarafından üretilen her içerik açıkça etiketlenecek; veri kaydetme, içe aktarma
                    ve silme işlemleri açık kullanıcı onayı gerektirecektir.
                  </li>
                </ul>
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-border bg-card">
        <div className="mx-auto flex max-w-6xl flex-col items-start justify-between gap-3 px-4 py-6 text-xs text-muted-foreground sm:flex-row sm:items-center sm:px-6 lg:px-8">
          <p>
            AI Finance Agent · Faz 1 Ön Yüz Temeli · v0.1.0 · Yalnızca eğitim ve sentetik veri
            kullanımı
          </p>
          <a
            href="/api/health"
            className="font-medium text-accent underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
          >
            /api/health (JSON)
          </a>
        </div>
      </footer>
    </div>
  );
}
