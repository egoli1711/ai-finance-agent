import type { ReactNode } from "react";
import Link from "next/link";
import { AlertTriangle, ArrowLeft, ShieldCheck, Wallet } from "lucide-react";

export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col bg-background">
      <header className="border-b border-border/80 bg-card/95 backdrop-blur-sm">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-4 py-3.5 sm:px-6">
          <Link
            href="/"
            className="flex items-center gap-2.5 rounded-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
          >
            <div
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground shadow-xs"
              aria-hidden="true"
            >
              <Wallet className="h-5 w-5" />
            </div>
            <div>
              <p className="text-sm font-semibold leading-tight tracking-tight text-foreground">
                AI Finance Agent
              </p>
              <p className="text-xs text-muted-foreground">Güvenli Oturum Merkezi</p>
            </div>
          </Link>

          <Link
            href="/"
            className="inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring sm:text-sm"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            Ana Sayfaya Dön
          </Link>
        </div>
      </header>

      <main
        id="main-content"
        className="flex flex-1 flex-col items-center justify-center px-4 py-10 sm:px-6 sm:py-14"
      >
        <div className="w-full max-w-md space-y-6">
          {children}

          <div
            role="note"
            className="rounded-xl border border-warning-border bg-warning-surface px-4 py-3 text-xs leading-relaxed text-warning"
          >
            <div className="flex items-start gap-2.5">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <p>
                <strong>Eğitim ve sentetik veri bildirimi:</strong> Bu platform yatırım tavsiyesi
                sunmaz. Lütfen yalnızca test/sentetik veriler kullanın; gerçek banka, kart veya
                kimlik bilgilerinizi girmeyin.
              </p>
            </div>
          </div>

          <div className="flex items-center justify-center gap-2 text-xs text-muted-foreground">
            <ShieldCheck className="h-3.5 w-3.5 text-accent" aria-hidden="true" />
            <span>Çerez tabanlı Supabase SSR oturum koruması</span>
          </div>
        </div>
      </main>
    </div>
  );
}
