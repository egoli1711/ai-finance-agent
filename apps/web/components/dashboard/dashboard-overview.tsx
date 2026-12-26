"use client";

import { useCallback, useEffect, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  CreditCard,
  FileBarChart2,
  PiggyBank,
  PlusCircle,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  TrendingUp,
  Wallet,
} from "lucide-react";
import type {
  CurrencyCode,
  DashboardSummaryDTO,
  RiskSeverity,
} from "@ai-finance/shared-contracts";
import { AuthAlert } from "@/components/auth/auth-alert";
import { DisclaimerBanner } from "@/components/ui/ai-badge";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { apiFetch, ApiClientError } from "@/lib/api/client";
import { CURRENCY_OPTIONS } from "@/lib/auth/schemas";
import {
  clampPercentForBar,
  formatDateTr,
  formatPercentTr,
  getCategoryLabelTr,
  getCurrentPeriodBounds,
  MONTH_LABELS_TR,
  RISK_SEVERITY_LABELS_TR,
  TX_TYPE_LABELS_TR,
} from "@/lib/finance/format";
import { cn, formatMinorCurrency } from "@/lib/utils";

interface DashboardOverviewProps {
  greetingName: string;
  initialCurrency: CurrencyCode;
  passwordUpdated?: boolean;
}

const RISK_BADGE_VARIANT: Readonly<
  Record<RiskSeverity, "accent" | "success" | "warning" | "destructive">
> = {
  info: "accent",
  low: "success",
  medium: "warning",
  high: "destructive",
};

function ChartsSkeleton() {
  return (
    <section
      aria-busy="true"
      aria-label="Harcama ve bütçe grafikleri yükleniyor"
      className="grid grid-cols-1 gap-6 lg:grid-cols-2"
    >
      <Card className="animate-pulse">
        <CardContent className="h-[420px] p-6">
          <div className="h-full w-full rounded-lg bg-muted/70" />
        </CardContent>
      </Card>
      <Card className="animate-pulse">
        <CardContent className="h-[420px] p-6">
          <div className="h-full w-full rounded-lg bg-muted/70" />
        </CardContent>
      </Card>
    </section>
  );
}

const DashboardCharts = dynamic(
  () => import("./dashboard-charts").then((m) => m.DashboardCharts),
  {
    ssr: false,
    loading: () => <ChartsSkeleton />,
  },
);

function DashboardSkeleton() {
  return (
    <div aria-busy="true" aria-label="Panel verileri yükleniyor" className="space-y-6">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {Array.from({ length: 6 }).map((_, index) => (
          <Card key={index} className="animate-pulse">
            <CardContent className="space-y-3 p-5">
              <div className="h-4 w-28 rounded bg-muted" />
              <div className="h-8 w-36 rounded bg-muted" />
              <div className="h-3 w-44 rounded bg-muted" />
            </CardContent>
          </Card>
        ))}
      </div>
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card className="animate-pulse">
          <CardContent className="h-80 p-6">
            <div className="h-full w-full rounded-lg bg-muted/70" />
          </CardContent>
        </Card>
        <Card className="animate-pulse">
          <CardContent className="h-80 p-6">
            <div className="h-full w-full rounded-lg bg-muted/70" />
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

export function DashboardOverview({
  greetingName,
  initialCurrency,
  passwordUpdated = false,
}: DashboardOverviewProps) {
  const bounds = getCurrentPeriodBounds();
  const [year, setYear] = useState<number>(bounds.year);
  const [month, setMonth] = useState<number>(bounds.month);
  const [currency, setCurrency] = useState<CurrencyCode>(initialCurrency);
  const [refreshTick, setRefreshTick] = useState<number>(0);
  const [summary, setSummary] = useState<DashboardSummaryDTO | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const loadSummary = useCallback(() => {
    setLoading(true);
    setErrorMessage(null);
    setRefreshTick((tick) => tick + 1);
  }, []);

  useEffect(() => {
    let active = true;
    const params = new URLSearchParams({
      year: String(year),
      month: String(month),
      currency,
    });

    apiFetch<DashboardSummaryDTO>(`/api/v1/dashboard/summary?${params.toString()}`)
      .then((data) => {
        if (!active) return;
        setSummary(data);
        setErrorMessage(null);
      })
      .catch((error: unknown) => {
        if (!active) return;
        if (error instanceof ApiClientError) {
          setErrorMessage(error.message);
        } else {
          setErrorMessage("Kontrol paneli verileri şu anda yüklenemedi. Lütfen tekrar deneyin.");
        }
        setSummary(null);
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [year, month, currency, refreshTick]);

  const yearOptions = [bounds.year - 2, bounds.year - 1, bounds.year, bounds.year + 1];

  const hasAnyFinancialData =
    summary !== null &&
    (summary.total_income_minor > 0 ||
      summary.total_expense_minor > 0 ||
      summary.total_debt_payment_minor > 0 ||
      summary.total_saving_minor > 0 ||
      summary.recent_transactions.length > 0 ||
      summary.budget_variances.length > 0 ||
      summary.goal_progress.length > 0);

  const globalBudget = summary?.budget_variances.find((b) => b.category_slug === null) ?? null;
  const overBudgetCount = (summary?.budget_variances ?? []).filter((b) => b.is_over_budget).length;
  const totalBudgetCount = summary?.budget_variances.length ?? 0;

  let budgetKpiValue = "—";
  let budgetKpiSubtext = "Henüz aktif bütçe tanımlanmadı";
  if (globalBudget) {
    budgetKpiValue = formatPercentTr(globalBudget.utilization_percent);
    budgetKpiSubtext = globalBudget.is_over_budget
      ? "Genel aylık bütçe limiti aşıldı"
      : `${formatMinorCurrency(globalBudget.actual_minor, currency)} / ${formatMinorCurrency(globalBudget.limit_minor, currency)}`;
  } else if (totalBudgetCount > 0) {
    budgetKpiValue = `${overBudgetCount} / ${totalBudgetCount} aşıldı`;
    budgetKpiSubtext = `${totalBudgetCount} kategori bütçesi takip ediliyor`;
  }

  const periodLabel = `${MONTH_LABELS_TR[month - 1] ?? String(month)} ${year}`;

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6 lg:px-8">
      {/* Header & Period Controls */}
      <section className="flex flex-col gap-4 rounded-2xl border border-slate-800 bg-primary p-6 text-primary-foreground shadow-sm lg:flex-row lg:items-end lg:justify-between">
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-700 bg-slate-900/80 px-3 py-0.5 text-xs font-medium text-sky-300">
              <Wallet className="h-3.5 w-3.5" aria-hidden="true" />
              Finans Özeti · {periodLabel}
            </span>
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-white sm:text-3xl">
            Hoş geldiniz, {greetingName}
          </h1>
          <p className="max-w-2xl text-sm leading-relaxed text-slate-300">
            Tüm tutarlar ve oranlar sunucu tarafındaki deterministik Finance Engine tarafından
            minor-unit tamsayı (kuruş/sent) üzerinden hesaplanır.
          </p>
        </div>

        <div className="flex flex-wrap items-end gap-2.5">
          <div className="space-y-1">
            <label htmlFor="dash-month" className="block text-[11px] font-medium text-slate-300">
              Ay
            </label>
            <select
              id="dash-month"
              value={month}
              onChange={(e) => setMonth(Number(e.target.value))}
              className="h-9 rounded-md border border-slate-600 bg-slate-900 px-2.5 text-xs font-medium text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-400"
            >
              {MONTH_LABELS_TR.map((label, idx) => (
                <option key={label} value={idx + 1}>
                  {label}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <label htmlFor="dash-year" className="block text-[11px] font-medium text-slate-300">
              Yıl
            </label>
            <select
              id="dash-year"
              value={year}
              onChange={(e) => setYear(Number(e.target.value))}
              className="h-9 rounded-md border border-slate-600 bg-slate-900 px-2.5 text-xs font-medium text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-400"
            >
              {yearOptions.map((y) => (
                <option key={y} value={y}>
                  {y}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <label htmlFor="dash-currency" className="block text-[11px] font-medium text-slate-300">
              Para Birimi
            </label>
            <select
              id="dash-currency"
              value={currency}
              onChange={(e) => setCurrency(e.target.value as CurrencyCode)}
              className="h-9 rounded-md border border-slate-600 bg-slate-900 px-2.5 text-xs font-medium text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-400"
            >
              {CURRENCY_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.value}
                </option>
              ))}
            </select>
          </div>

          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={loadSummary}
            disabled={loading}
            className="border-slate-600 bg-slate-900 text-slate-100 hover:bg-slate-800 hover:text-white"
          >
            <RefreshCw className={cn("h-3.5 w-3.5", loading && "animate-spin")} aria-hidden="true" />
            Yenile
          </Button>
        </div>
      </section>

      {passwordUpdated ? (
        <AuthAlert variant="success" message="Şifreniz başarıyla güncellendi." />
      ) : null}

      {/* Quick Actions */}
      <section aria-labelledby="quick-actions-heading" className="space-y-2">
        <h2 id="quick-actions-heading" className="sr-only">
          Hızlı İşlemler
        </h2>
        <div className="flex flex-wrap gap-2.5">
          <Link href="/asistan" className={buttonVariants({ variant: "accent", size: "sm" })}>
            <Sparkles className="h-4 w-4" aria-hidden="true" />
            AI Analizi Başlat
          </Link>
          <Link href="/islemler" className={buttonVariants({ variant: "outline", size: "sm" })}>
            <PlusCircle className="h-4 w-4" aria-hidden="true" />
            İşlem Ekle / CSV Yükle
          </Link>
          <Link href="/butce" className={buttonVariants({ variant: "outline", size: "sm" })}>
            <PiggyBank className="h-4 w-4" aria-hidden="true" />
            Bütçe &amp; Hedef Tanımla
          </Link>
          <Link href="/raporlar" className={buttonVariants({ variant: "outline", size: "sm" })}>
            <FileBarChart2 className="h-4 w-4" aria-hidden="true" />
            PDF Raporlar
          </Link>
        </div>
      </section>

      {/* States */}
      {loading ? (
        <DashboardSkeleton />
      ) : errorMessage ? (
        <Card className="border-destructive/30">
          <CardHeader>
            <h2 className="text-lg font-semibold text-foreground">Panel Verileri Alınamadı</h2>
            <CardDescription>
              Sunucu yanıtı beklenirken bir sorun oluştu. Bu ekranda tahmini veya sahte veri
              gösterilmez.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <AuthAlert variant="error" message={errorMessage} />
            <div className="flex flex-wrap gap-2.5">
              <Button type="button" variant="accent" size="sm" onClick={loadSummary}>
                <RefreshCw className="h-4 w-4" aria-hidden="true" />
                Tekrar Dene
              </Button>
              <Link href="/ayarlar" className={buttonVariants({ variant: "outline", size: "sm" })}>
                Profil ve Ayarlar
              </Link>
            </div>
          </CardContent>
        </Card>
      ) : !hasAnyFinancialData || !summary ? (
        <EmptyState
          icon={Wallet}
          title={`${periodLabel} (${currency}) için henüz finansal veri bulunmuyor`}
          description="Doğruluk ilkesi gereği gerçek veri yokken örnek veya tahmini bakiye gösterilmez. İlk işleminizi manuel olarak ekleyebilir, CSV içe aktarabilir veya AI Asistan ile serbest metin analizi başlatabilirsiniz."
          action={
            <>
              <Link href="/asistan" className={buttonVariants({ variant: "accent" })}>
                <Sparkles className="h-4 w-4" aria-hidden="true" />
                AI Asistan ile Başla
              </Link>
              <Link href="/islemler" className={buttonVariants({ variant: "outline" })}>
                <PlusCircle className="h-4 w-4" aria-hidden="true" />
                İlk İşlemi Ekle
              </Link>
            </>
          }
        />
      ) : (
        <div className="space-y-6">
          {/* 6 KPI Cards */}
          <section aria-labelledby="kpi-heading" className="space-y-3">
            <h2 id="kpi-heading" className="text-lg font-semibold tracking-tight text-foreground">
              Temel Finansal Göstergeler
            </h2>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
              <Card>
                <CardHeader className="pb-2">
                  <div className="flex items-center justify-between text-xs font-medium text-muted-foreground">
                    <span>Aylık Gelir</span>
                    <ArrowUpRight className="h-4 w-4 text-success" aria-hidden="true" />
                  </div>
                  <CardTitle className="text-2xl font-bold text-success tabular-nums">
                    {formatMinorCurrency(summary.total_income_minor, summary.currency)}
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <p className="text-xs text-muted-foreground">Doğrulanmış dönem gelir toplamı</p>
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="pb-2">
                  <div className="flex items-center justify-between text-xs font-medium text-muted-foreground">
                    <span>Aylık Gider</span>
                    <ArrowDownRight className="h-4 w-4 text-destructive" aria-hidden="true" />
                  </div>
                  <CardTitle className="text-2xl font-bold text-foreground tabular-nums">
                    {formatMinorCurrency(summary.total_expense_minor, summary.currency)}
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <p className="text-xs text-muted-foreground">
                    Kategorilere ayrılmış harcama toplamı
                  </p>
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="pb-2">
                  <div className="flex items-center justify-between text-xs font-medium text-muted-foreground">
                    <span>Net Nakit Akışı</span>
                    <TrendingUp className="h-4 w-4 text-accent" aria-hidden="true" />
                  </div>
                  <CardTitle
                    className={cn(
                      "text-2xl font-bold tabular-nums",
                      summary.net_cashflow_minor < 0 ? "text-destructive" : "text-accent",
                    )}
                  >
                    {formatMinorCurrency(summary.net_cashflow_minor, summary.currency)}
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <p className="text-xs text-muted-foreground">
                    Tasarruf katkısı:{" "}
                    <span className="font-medium tabular-nums text-foreground">
                      {formatMinorCurrency(summary.total_saving_minor, summary.currency)}
                    </span>
                  </p>
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="pb-2">
                  <div className="flex items-center justify-between text-xs font-medium text-muted-foreground">
                    <span>Tasarruf Oranı</span>
                    <PiggyBank className="h-4 w-4 text-teal-600" aria-hidden="true" />
                  </div>
                  <CardTitle className="text-2xl font-bold text-foreground tabular-nums">
                    {formatPercentTr(summary.savings_rate_percent)}
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <p className="text-xs text-muted-foreground">
                    Finance Engine tarafından hesaplanan dönem oranı
                  </p>
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="pb-2">
                  <div className="flex items-center justify-between text-xs font-medium text-muted-foreground">
                    <span>Borç Yükü</span>
                    <CreditCard className="h-4 w-4 text-amber-600" aria-hidden="true" />
                  </div>
                  <CardTitle className="text-2xl font-bold text-foreground tabular-nums">
                    {formatPercentTr(summary.debt_to_income_percent)}
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <p className="text-xs text-muted-foreground">
                    Borç ödemesi:{" "}
                    <span className="font-medium tabular-nums text-foreground">
                      {formatMinorCurrency(summary.total_debt_payment_minor, summary.currency)}
                    </span>
                  </p>
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="pb-2">
                  <div className="flex items-center justify-between text-xs font-medium text-muted-foreground">
                    <span>Bütçe Kullanımı</span>
                    <ShieldAlert
                      className={cn(
                        "h-4 w-4",
                        overBudgetCount > 0 || globalBudget?.is_over_budget
                          ? "text-destructive"
                          : "text-accent",
                      )}
                      aria-hidden="true"
                    />
                  </div>
                  <CardTitle className="text-2xl font-bold text-foreground tabular-nums">
                    {budgetKpiValue}
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <p className="text-xs text-muted-foreground">{budgetKpiSubtext}</p>
                </CardContent>
              </Card>
            </div>
          </section>

          {/* Charts */}
          <DashboardCharts
            categoryTotals={summary.category_totals}
            budgetVariances={summary.budget_variances}
            currency={summary.currency}
            periodLabel={periodLabel}
          />

          {/* Risk Signals & Recent Transactions */}
          <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {/* Risk Signals */}
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between gap-2">
                  <CardTitle className="text-base">Aktif Risk Sinyalleri</CardTitle>
                  <Badge variant={summary.risk_signals.length > 0 ? "warning" : "success"}>
                    {summary.risk_signals.length} sinyal
                  </Badge>
                </div>
                <CardDescription>
                  Deterministik eşik kurallarıyla tespit edilen finansal dikkat başlıkları.
                </CardDescription>
              </CardHeader>
              <CardContent>
                {summary.risk_signals.length === 0 ? (
                  <p className="rounded-lg bg-success-surface px-4 py-3 text-sm text-success">
                    Bu dönem için aktif bir risk sinyali bulunmuyor.
                  </p>
                ) : (
                  <ul className="space-y-3">
                    {summary.risk_signals.map((signal) => (
                      <li
                        key={`${signal.code}-${signal.evidence_metric}`}
                        className="rounded-lg border border-border bg-muted/30 p-3.5"
                      >
                        <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
                          <Badge variant={RISK_BADGE_VARIANT[signal.severity]}>
                            <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                            {RISK_SEVERITY_LABELS_TR[signal.severity]}
                          </Badge>
                          <span className="font-mono text-[11px] text-muted-foreground">
                            {signal.evidence_metric}
                          </span>
                        </div>
                        <p className="text-sm leading-relaxed text-foreground">{signal.message_tr}</p>
                      </li>
                    ))}
                  </ul>
                )}
              </CardContent>
            </Card>

            {/* Recent Transactions */}
            <Card>
              <CardHeader className="flex-row items-center justify-between space-y-0">
                <div className="space-y-1">
                  <CardTitle className="text-base">Son İşlemler</CardTitle>
                  <CardDescription>Döneme ait en güncel kayıtlarınız.</CardDescription>
                </div>
                <Link
                  href="/islemler"
                  className={buttonVariants({ variant: "ghost", size: "sm" })}
                >
                  Tümünü Gör
                </Link>
              </CardHeader>
              <CardContent>
                {summary.recent_transactions.length === 0 ? (
                  <p className="py-6 text-center text-sm text-muted-foreground">
                    Bu dönemde kayıtlı işlem bulunmuyor.
                  </p>
                ) : (
                  <ul className="divide-y divide-border">
                    {summary.recent_transactions.slice(0, 8).map((tx) => (
                      <li key={tx.id} className="flex items-center justify-between gap-3 py-3">
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium text-foreground">
                            {tx.description}
                          </p>
                          <p className="text-xs text-muted-foreground">
                            {formatDateTr(tx.occurred_at)} ·{" "}
                            {getCategoryLabelTr(tx.category_slug)} · {TX_TYPE_LABELS_TR[tx.type]}
                          </p>
                        </div>
                        <span
                          className={cn(
                            "shrink-0 text-sm font-semibold tabular-nums",
                            tx.type === "income"
                              ? "text-success"
                              : tx.type === "saving"
                                ? "text-teal-700"
                                : "text-foreground",
                          )}
                        >
                          {tx.type === "income" ? "+" : "-"}
                          {formatMinorCurrency(tx.amount_minor, tx.currency)}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </CardContent>
            </Card>
          </section>

          {/* Goals Progress Summary */}
          {summary.goal_progress.length > 0 ? (
            <section aria-labelledby="goals-preview-heading">
              <Card>
                <CardHeader className="flex-row items-center justify-between space-y-0">
                  <div className="space-y-1">
                    <h2 id="goals-preview-heading" className="text-base font-semibold">
                      Tasarruf Hedefleri İlerlemesi
                    </h2>
                    <CardDescription>Aktif hedeflerinizin sunucu hesaplı durumu.</CardDescription>
                  </div>
                  <Link href="/butce" className={buttonVariants({ variant: "ghost", size: "sm" })}>
                    Yönet
                  </Link>
                </CardHeader>
                <CardContent>
                  <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
                    {summary.goal_progress.map((goal) => (
                      <div
                        key={goal.title}
                        className="space-y-2 rounded-lg border border-border bg-muted/20 p-4"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <p className="truncate text-sm font-semibold text-foreground">
                            {goal.title}
                          </p>
                          <span className="text-xs font-semibold text-accent tabular-nums">
                            {formatPercentTr(goal.progress_percent)}
                          </span>
                        </div>
                        <div
                          className="h-2 w-full overflow-hidden rounded-full bg-secondary"
                          role="progressbar"
                          aria-valuenow={Math.round(clampPercentForBar(goal.progress_percent))}
                          aria-valuemin={0}
                          aria-valuemax={100}
                          aria-label={`${goal.title} ilerleme yüzdesi`}
                        >
                          <div
                            className="h-full rounded-full bg-teal-600 transition-all"
                            style={{ width: `${clampPercentForBar(goal.progress_percent)}%` }}
                          />
                        </div>
                        <p className="text-xs text-muted-foreground tabular-nums">
                          {formatMinorCurrency(goal.current_minor, summary.currency)} /{" "}
                          {formatMinorCurrency(goal.target_minor, summary.currency)}
                        </p>
                      </div>
                    ))}
                  </div>
                </CardContent>
              </Card>
            </section>
          ) : null}
        </div>
      )}

      <DisclaimerBanner />
    </div>
  );
}
