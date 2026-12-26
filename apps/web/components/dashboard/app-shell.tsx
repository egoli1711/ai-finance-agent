"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  FileBarChart2,
  LayoutDashboard,
  LogOut,
  Menu,
  PiggyBank,
  ReceiptText,
  Settings,
  ShieldCheck,
  Sparkles,
  Wallet,
  X,
} from "lucide-react";
import type { CurrencyCode } from "@ai-finance/shared-contracts";
import { signOutAction } from "@/app/(auth)/actions";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

interface NavItem {
  href: string;
  label: string;
  description: string;
  icon: typeof LayoutDashboard;
}

const NAV_ITEMS: readonly NavItem[] = [
  {
    href: "/dashboard",
    label: "Panel",
    description: "Özet metrikler ve grafikler",
    icon: LayoutDashboard,
  },
  {
    href: "/asistan",
    label: "AI Asistan",
    description: "7 ajanlı analiz ve öneriler",
    icon: Sparkles,
  },
  {
    href: "/islemler",
    label: "İşlemler",
    description: "Manuel kayıt ve CSV aktarma",
    icon: ReceiptText,
  },
  {
    href: "/butce",
    label: "Bütçe & Hedefler",
    description: "Limitler ve tasarruf takibi",
    icon: PiggyBank,
  },
  {
    href: "/raporlar",
    label: "Raporlar",
    description: "PDF dönem raporları",
    icon: FileBarChart2,
  },
  {
    href: "/ayarlar",
    label: "Ayarlar",
    description: "Profil, KVKK ve veri hakları",
    icon: Settings,
  },
] as const;

export interface AppShellProps {
  userEmail: string;
  displayName: string | null;
  defaultCurrency: CurrencyCode;
  children: React.ReactNode;
}

export function AppShell({ userEmail, displayName, defaultCurrency, children }: AppShellProps) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);

  const visibleName =
    displayName && displayName.trim().length > 0 ? displayName.trim() : userEmail || "Kullanıcı";

  useEffect(() => {
    if (!mobileOpen) {
      return;
    }

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setMobileOpen(false);
      }
    }

    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [mobileOpen]);

  const isActive = (href: string) => pathname === href || pathname.startsWith(`${href}/`);

  const renderNavLinks = (onNavigate?: () => void) => (
    <nav aria-label="Ana uygulama menüsü" className="flex-1 space-y-1 px-3 py-4">
      {NAV_ITEMS.map((item) => {
        const Icon = item.icon;
        const active = isActive(item.href);

        return (
          <Link
            key={item.href}
            href={item.href}
            onClick={onNavigate}
            aria-current={active ? "page" : undefined}
            className={cn(
              "group flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2",
              active
                ? "bg-primary text-primary-foreground shadow-xs"
                : "text-slate-700 hover:bg-muted hover:text-foreground",
            )}
          >
            <Icon
              className={cn(
                "h-4 w-4 shrink-0",
                active
                  ? "text-sky-300"
                  : "text-muted-foreground group-hover:text-foreground",
              )}
              aria-hidden="true"
            />
            <span className="min-w-0 truncate">{item.label}</span>
          </Link>
        );
      })}
    </nav>
  );

  const renderSidebarFooter = () => (
    <div className="border-t border-border p-3">
      <div className="mb-3 rounded-lg border border-border bg-muted/50 px-3 py-2.5">
        <div className="flex items-center gap-1.5 text-[11px] font-medium text-success">
          <ShieldCheck className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>RLS Korumalı Oturum</span>
        </div>
        <p className="mt-1 truncate text-xs font-semibold text-foreground">{visibleName}</p>
        <p className="truncate text-[11px] text-muted-foreground">
          {userEmail} · {defaultCurrency}
        </p>
      </div>

      <form action={signOutAction}>
        <Button type="submit" variant="outline" size="sm" className="w-full justify-center">
          <LogOut className="h-4 w-4" aria-hidden="true" />
          Çıkış Yap
        </Button>
      </form>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-background">
      {/* Desktop sidebar */}
      <aside className="hidden lg:fixed lg:inset-y-0 lg:left-0 lg:z-20 lg:flex lg:w-64 lg:flex-col lg:border-r lg:border-border lg:bg-card">
        <div className="flex h-16 shrink-0 items-center gap-3 border-b border-border px-4">
          <Link
            href="/dashboard"
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground shadow-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            aria-label="AI Finance Agent Kontrol Paneli"
          >
            <Wallet className="h-5 w-5" aria-hidden="true" />
          </Link>
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold tracking-tight text-foreground">
              AI Finance Agent
            </p>
            <p className="truncate text-[11px] text-muted-foreground">0 TL Eğitim Platformu</p>
          </div>
        </div>

        {renderNavLinks()}
        {renderSidebarFooter()}
      </aside>

      {/* Mobile slide-over drawer */}
      {mobileOpen ? (
        <div className="fixed inset-0 z-40 lg:hidden" role="presentation">
          <div
            className="fixed inset-0 bg-slate-950/50 backdrop-blur-[1px]"
            aria-hidden="true"
            onClick={() => setMobileOpen(false)}
          />
          <aside
            aria-label="Mobil gezinme menüsü"
            className="fixed inset-y-0 left-0 z-50 flex w-72 max-w-[85vw] flex-col border-r border-border bg-card shadow-xl"
          >
            <div className="flex h-16 shrink-0 items-center justify-between border-b border-border px-4">
              <div className="flex items-center gap-2.5">
                <div
                  className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary text-primary-foreground"
                  aria-hidden="true"
                >
                  <Wallet className="h-4 w-4" />
                </div>
                <span className="text-sm font-semibold text-foreground">AI Finance Agent</span>
              </div>
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                aria-label="Menüyü kapat"
                className="rounded-md p-2 text-muted-foreground hover:bg-muted hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <X className="h-5 w-5" aria-hidden="true" />
              </button>
            </div>
            {renderNavLinks(() => setMobileOpen(false))}
            {renderSidebarFooter()}
          </aside>
        </div>
      ) : null}

      {/* Main area */}
      <div className="flex min-w-0 flex-1 flex-col lg:pl-64">
        <header className="sticky top-0 z-10 flex h-14 items-center justify-between border-b border-border/80 bg-card/95 px-4 backdrop-blur-sm lg:hidden">
          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Gezinme menüsünü aç"
              aria-expanded={mobileOpen}
              className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-border bg-card text-foreground hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <Menu className="h-5 w-5" aria-hidden="true" />
            </button>
            <span className="text-sm font-semibold tracking-tight text-foreground">
              AI Finance Agent
            </span>
          </div>

          <Link
            href="/asistan"
            className="inline-flex items-center gap-1 rounded-full border border-violet-200 bg-violet-50 px-2.5 py-1 text-xs font-medium text-violet-800"
          >
            <Sparkles className="h-3 w-3" aria-hidden="true" />
            AI Asistan
          </Link>
        </header>

        <main id="main-content" className="min-w-0 flex-1">
          {children}
        </main>
      </div>
    </div>
  );
}
