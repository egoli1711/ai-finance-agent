"use client";

import { useCallback, useEffect, useState } from "react";
import dynamic from "next/dynamic";
import { zodResolver } from "@hookform/resolvers/zod";
import {
  AlertTriangle,
  Loader2,
  Pencil,
  PiggyBank,
  Plus,
  RefreshCw,
  Target,
  Trash2,
} from "lucide-react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import type {
  BudgetRecord,
  CurrencyCode,
  DashboardSummaryDTO,
  SavingsGoalRecord,
} from "@ai-finance/shared-contracts";
import { AuthAlert } from "@/components/auth/auth-alert";
import { DisclaimerBanner } from "@/components/ui/ai-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { DialogConfirm } from "@/components/ui/dialog-confirm";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiFetch, ApiClientError } from "@/lib/api/client";
import { CURRENCY_OPTIONS } from "@/lib/auth/schemas";
import {
  CATEGORY_OPTIONS_TR,
  clampPercentForBar,
  formatDateTr,
  formatMinorToTurkishInput,
  formatPercentTr,
  getCategoryLabelTr,
  getCurrentPeriodBounds,
  MONTH_LABELS_TR,
  parseTurkishAmountToMinor,
} from "@/lib/finance/format";
import { cn, formatMinorCurrency } from "@/lib/utils";

const budgetSchema = z.object({
  categorySlug: z.string(),
  limitText: z
    .string()
    .trim()
    .min(1, "Bütçe limiti zorunludur.")
    .refine((v) => {
      const m = parseTurkishAmountToMinor(v);
      return m !== null && m > 0;
    }, "Geçerli pozitif Türkçe tutar girin."),
  currency: z.enum(["TRY", "USD", "EUR", "GBP"]),
});

type BudgetFormValues = z.infer<typeof budgetSchema>;

const goalSchema = z.object({
  title: z
    .string()
    .trim()
    .min(2, "Hedef adı en az 2 karakter olmalıdır.")
    .max(120, "Hedef adı en fazla 120 karakter olabilir."),
  targetText: z
    .string()
    .trim()
    .min(1, "Hedef tutarı zorunludur.")
    .refine((v) => {
      const m = parseTurkishAmountToMinor(v);
      return m !== null && m > 0;
    }, "Geçerli pozitif Türkçe tutar girin."),
  currentText: z
    .string()
    .trim()
    .refine((v) => {
      if (v === "") return true;
      const m = parseTurkishAmountToMinor(v);
      return m !== null && m >= 0;
    }, "Geçerli Türkçe tutar girin."),
  currency: z.enum(["TRY", "USD", "EUR", "GBP"]),
  targetDate: z.string(),
});

type GoalFormValues = z.infer<typeof goalSchema>;

function BudgetChartSkeleton() {
  return (
    <Card aria-busy="true" aria-label="Bütçe karşılaştırma grafiği yükleniyor" className="animate-pulse">
      <CardHeader>
        <div className="h-5 w-56 rounded bg-muted" />
      </CardHeader>
      <CardContent>
        <div className="h-[260px] w-full rounded-lg bg-muted/70" />
      </CardContent>
    </Card>
  );
}

const BudgetChart = dynamic(() => import("./budget-chart").then((m) => m.BudgetChart), {
  ssr: false,
  loading: () => <BudgetChartSkeleton />,
});

interface BudgetGoalsViewProps {
  defaultCurrency: CurrencyCode;
}

export function BudgetGoalsView({ defaultCurrency }: BudgetGoalsViewProps) {
  const bounds = getCurrentPeriodBounds();
  const [year, setYear] = useState(bounds.year);
  const [month, setMonth] = useState(bounds.month);
  const [currency, setCurrency] = useState<CurrencyCode>(defaultCurrency);

  const [budgets, setBudgets] = useState<BudgetRecord[]>([]);
  const [goals, setGoals] = useState<SavingsGoalRecord[]>([]);
  const [summary, setSummary] = useState<DashboardSummaryDTO | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const [budgetFormOpen, setBudgetFormOpen] = useState(false);
  const [editingBudget, setEditingBudget] = useState<BudgetRecord | null>(null);
  const [savingBudget, setSavingBudget] = useState(false);

  const [goalFormOpen, setGoalFormOpen] = useState(false);
  const [editingGoal, setEditingGoal] = useState<SavingsGoalRecord | null>(null);
  const [savingGoal, setSavingGoal] = useState(false);

  const [deleteTarget, setDeleteTarget] = useState<
    | { kind: "budget"; id: string; label: string }
    | { kind: "goal"; id: string; label: string }
    | null
  >(null);
  const [isDeleting, setIsDeleting] = useState(false);

  const budgetForm = useForm<BudgetFormValues>({
    resolver: zodResolver(budgetSchema),
    defaultValues: { categorySlug: "market-gida", limitText: "", currency: defaultCurrency },
  });

  const goalForm = useForm<GoalFormValues>({
    resolver: zodResolver(goalSchema),
    defaultValues: {
      title: "",
      targetText: "",
      currentText: "0",
      currency: defaultCurrency,
      targetDate: "",
    },
  });

  const [refreshTick, setRefreshTick] = useState(0);

  const loadData = useCallback(() => {
    setLoading(true);
    setErrorMsg(null);
    setRefreshTick((tick) => tick + 1);
  }, []);

  useEffect(() => {
    let active = true;
    const qs = new URLSearchParams({
      year: String(year),
      month: String(month),
      currency,
    }).toString();

    Promise.all([
      apiFetch<BudgetRecord[]>(`/api/v1/budgets?${qs}`),
      apiFetch<SavingsGoalRecord[]>(`/api/v1/goals`),
      apiFetch<DashboardSummaryDTO>(`/api/v1/dashboard/summary?${qs}`).catch(() => null),
    ])
      .then(([budgetRes, goalRes, summaryRes]) => {
        if (!active) return;
        setBudgets(Array.isArray(budgetRes) ? budgetRes : []);
        setGoals(Array.isArray(goalRes) ? goalRes : []);
        setSummary(summaryRes);
        setErrorMsg(null);
      })
      .catch((error: unknown) => {
        if (!active) return;
        setErrorMsg(
          error instanceof ApiClientError
            ? error.message
            : "Bütçe ve hedef verileri yüklenemedi.",
        );
        setBudgets([]);
        setGoals([]);
        setSummary(null);
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [year, month, currency, refreshTick]);

  const onSaveBudget = budgetForm.handleSubmit(async (values) => {
    const limitMinor = parseTurkishAmountToMinor(values.limitText);
    if (limitMinor === null || limitMinor <= 0) {
      return;
    }
    setSavingBudget(true);
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const payload = {
        category_slug: values.categorySlug === "" ? null : values.categorySlug,
        period_year: year,
        period_month: month,
        limit_minor: limitMinor,
        currency: values.currency,
      };
      if (editingBudget) {
        await apiFetch(`/api/v1/budgets/${editingBudget.id}`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
        setSuccessMsg("Bütçe limiti güncellendi.");
      } else {
        await apiFetch("/api/v1/budgets", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        setSuccessMsg("Yeni aylık bütçe oluşturuldu.");
      }
      setBudgetFormOpen(false);
      setEditingBudget(null);
      loadData();
    } catch (error) {
      setErrorMsg(error instanceof ApiClientError ? error.message : "Bütçe kaydedilemedi.");
    } finally {
      setSavingBudget(false);
    }
  });

  const onSaveGoal = goalForm.handleSubmit(async (values) => {
    const targetMinor = parseTurkishAmountToMinor(values.targetText);
    const currentMinor =
      values.currentText.trim() === "" ? 0 : parseTurkishAmountToMinor(values.currentText);
    if (targetMinor === null || targetMinor <= 0 || currentMinor === null) {
      return;
    }
    setSavingGoal(true);
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const payload = {
        title: values.title,
        target_minor: targetMinor,
        current_minor: currentMinor,
        currency: values.currency,
        target_date: values.targetDate.trim() || null,
      };
      if (editingGoal) {
        await apiFetch(`/api/v1/goals/${editingGoal.id}`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
        setSuccessMsg("Tasarruf hedefi güncellendi.");
      } else {
        await apiFetch("/api/v1/goals", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        setSuccessMsg("Yeni tasarruf hedefi oluşturuldu.");
      }
      setGoalFormOpen(false);
      setEditingGoal(null);
      loadData();
    } catch (error) {
      setErrorMsg(error instanceof ApiClientError ? error.message : "Hedef kaydedilemedi.");
    } finally {
      setSavingGoal(false);
    }
  });

  const handleConfirmDelete = async () => {
    if (!deleteTarget) {
      return;
    }
    setIsDeleting(true);
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const url =
        deleteTarget.kind === "budget"
          ? `/api/v1/budgets/${deleteTarget.id}`
          : `/api/v1/goals/${deleteTarget.id}`;
      await apiFetch(url, { method: "DELETE" });
      setSuccessMsg(`"${deleteTarget.label}" silindi.`);
      setDeleteTarget(null);
      loadData();
    } catch (error) {
      setErrorMsg(error instanceof ApiClientError ? error.message : "Kayıt silinemedi.");
    } finally {
      setIsDeleting(false);
    }
  };

  const budgetVariances = summary?.budget_variances ?? [];

  const yearOptions = [bounds.year - 1, bounds.year, bounds.year + 1];

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6 lg:px-8">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div className="space-y-1">
          <h1 className="text-2xl font-bold tracking-tight text-foreground sm:text-3xl">
            Bütçe ve Hedefler
          </h1>
          <p className="text-sm text-muted-foreground">
            Aylık kategori limitlerinizi ve tasarruf hedeflerinizi deterministik sunucu
            hesaplarıyla takip edin.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Ay seçimi"
            value={month}
            onChange={(e) => setMonth(Number(e.target.value))}
            className="h-9 rounded-md border border-input bg-card px-2.5 text-xs text-foreground"
          >
            {MONTH_LABELS_TR.map((m, idx) => (
              <option key={m} value={idx + 1}>
                {m}
              </option>
            ))}
          </select>
          <select
            aria-label="Yıl seçimi"
            value={year}
            onChange={(e) => setYear(Number(e.target.value))}
            className="h-9 rounded-md border border-input bg-card px-2.5 text-xs text-foreground"
          >
            {yearOptions.map((y) => (
              <option key={y} value={y}>
                {y}
              </option>
            ))}
          </select>
          <select
            aria-label="Para birimi"
            value={currency}
            onChange={(e) => setCurrency(e.target.value as CurrencyCode)}
            className="h-9 rounded-md border border-input bg-card px-2.5 text-xs text-foreground"
          >
            {CURRENCY_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.value}
              </option>
            ))}
          </select>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={loadData}
            disabled={loading}
          >
            <RefreshCw className={cn("h-4 w-4", loading && "animate-spin")} aria-hidden="true" />
            Yenile
          </Button>
        </div>
      </div>

      {errorMsg ? <AuthAlert variant="error" message={errorMsg} /> : null}
      {successMsg ? <AuthAlert variant="success" message={successMsg} /> : null}

      {/* Monthly Budgets */}
      <section aria-labelledby="budgets-heading" className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="budgets-heading" className="text-lg font-semibold text-foreground">
            Aylık Kategori Bütçeleri ({MONTH_LABELS_TR[month - 1]} {year})
          </h2>
          <Button
            type="button"
            variant="accent"
            size="sm"
            onClick={() => {
              setEditingBudget(null);
              budgetForm.reset({ categorySlug: "market-gida", limitText: "", currency });
              setBudgetFormOpen(true);
            }}
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            Bütçe Ekle
          </Button>
        </div>

        {budgetFormOpen ? (
          <Card className="border-accent/40">
            <CardHeader>
              <h3 className="text-base font-semibold">
                {editingBudget ? "Bütçe Limitini Güncelle" : "Yeni Aylık Bütçe"}
              </h3>
            </CardHeader>
            <CardContent>
              <form
                onSubmit={(e) => {
                  void onSaveBudget(e);
                }}
                noValidate
                className="grid grid-cols-1 gap-4 sm:grid-cols-4"
              >
                <div className="space-y-1.5 sm:col-span-2">
                  <Label htmlFor="b-cat">Kategori</Label>
                  <select
                    id="b-cat"
                    className="flex h-10 w-full rounded-md border border-input bg-card px-3 text-sm"
                    {...budgetForm.register("categorySlug")}
                  >
                    <option value="">Genel Aylık Bütçe</option>
                    {CATEGORY_OPTIONS_TR.map((c) => (
                      <option key={c.slug} value={c.slug}>
                        {c.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="b-limit">Limit (örn. 6.500,00)</Label>
                  <Input
                    id="b-limit"
                    inputMode="decimal"
                    placeholder="6.500,00"
                    {...budgetForm.register("limitText")}
                  />
                  {budgetForm.formState.errors.limitText ? (
                    <p role="alert" className="text-xs text-destructive">
                      {budgetForm.formState.errors.limitText.message}
                    </p>
                  ) : null}
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="b-curr">Para Birimi</Label>
                  <select
                    id="b-curr"
                    className="flex h-10 w-full rounded-md border border-input bg-card px-3 text-sm"
                    {...budgetForm.register("currency")}
                  >
                    {CURRENCY_OPTIONS.map((o) => (
                      <option key={o.value} value={o.value}>
                        {o.value}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="flex justify-end gap-2 sm:col-span-4">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => setBudgetFormOpen(false)}
                  >
                    Vazgeç
                  </Button>
                  <Button type="submit" variant="accent" size="sm" disabled={savingBudget}>
                    {savingBudget ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                        Kaydediliyor...
                      </>
                    ) : (
                      "Kaydet"
                    )}
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>
        ) : null}

        {loading ? (
          <Card className="animate-pulse">
            <CardContent className="h-32 p-6" />
          </Card>
        ) : budgets.length === 0 ? (
          <EmptyState
            icon={PiggyBank}
            title="Bu dönem için bütçe tanımlanmadı"
            description="Kategori bazlı harcama limiti ekleyerek bütçe aşımı uyarılarını ve karşılaştırma grafiğini etkinleştirin."
          />
        ) : (
          <div className="space-y-4">
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
              {budgets.map((budget) => {
                const variance = summary?.budget_variances.find(
                  (v) => v.category_slug === budget.category_slug,
                );
                const utilPct = variance?.utilization_percent ?? null;
                const isOver = variance?.is_over_budget ?? false;
                const label = budget.category_slug
                  ? getCategoryLabelTr(budget.category_slug)
                  : "Genel Aylık Bütçe";

                return (
                  <Card key={budget.id} className={cn(isOver && "border-destructive/40")}>
                    <CardHeader className="pb-2">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <CardTitle className="truncate text-base">{label}</CardTitle>
                          <CardDescription className="tabular-nums">
                            Limit: {formatMinorCurrency(budget.limit_minor, budget.currency)}
                          </CardDescription>
                        </div>
                        <div className="flex shrink-0 gap-1">
                          <Button
                            type="button"
                            variant="ghost"
                            size="icon"
                            className="h-8 w-8"
                            aria-label={`${label} bütçesini düzenle`}
                            onClick={() => {
                              setEditingBudget(budget);
                              budgetForm.reset({
                                categorySlug: budget.category_slug ?? "",
                                limitText: formatMinorToTurkishInput(budget.limit_minor),
                                currency: budget.currency,
                              });
                              setBudgetFormOpen(true);
                            }}
                          >
                            <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                          </Button>
                          <Button
                            type="button"
                            variant="ghost"
                            size="icon"
                            className="h-8 w-8 text-destructive hover:bg-red-50"
                            aria-label={`${label} bütçesini sil`}
                            onClick={() =>
                              setDeleteTarget({ kind: "budget", id: budget.id, label })
                            }
                          >
                            <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                          </Button>
                        </div>
                      </div>
                    </CardHeader>
                    <CardContent className="space-y-2.5">
                      <div className="flex items-center justify-between text-xs">
                        <span className="text-muted-foreground tabular-nums">
                          {variance
                            ? `Gerçekleşen: ${formatMinorCurrency(variance.actual_minor, budget.currency)}`
                            : "Dönem özeti bekleniyor"}
                        </span>
                        {utilPct ? (
                          <Badge variant={isOver ? "destructive" : "accent"}>
                            {isOver ? (
                              <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                            ) : null}
                            {formatPercentTr(utilPct)}
                          </Badge>
                        ) : null}
                      </div>
                      <div
                        className="h-2.5 w-full overflow-hidden rounded-full bg-secondary"
                        role="progressbar"
                        aria-valuenow={Math.round(clampPercentForBar(utilPct))}
                        aria-valuemin={0}
                        aria-valuemax={100}
                        aria-label={`${label} kullanım oranı`}
                      >
                        <div
                          className={cn(
                            "h-full rounded-full transition-all",
                            isOver ? "bg-destructive" : "bg-accent",
                          )}
                          style={{ width: `${clampPercentForBar(utilPct)}%` }}
                        />
                      </div>
                      {isOver ? (
                        <p className="text-xs font-medium text-destructive">Bütçe limiti aşıldı.</p>
                      ) : null}
                    </CardContent>
                  </Card>
                );
              })}
            </div>

            {budgetVariances.length > 0 ? (
              <BudgetChart variances={budgetVariances} currency={currency} />
            ) : null}
          </div>
        )}
      </section>

      {/* Savings Goals */}
      <section aria-labelledby="goals-heading" className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="goals-heading" className="text-lg font-semibold text-foreground">
            Tasarruf Hedefleri
          </h2>
          <Button
            type="button"
            variant="accent"
            size="sm"
            onClick={() => {
              setEditingGoal(null);
              goalForm.reset({
                title: "",
                targetText: "",
                currentText: "0",
                currency,
                targetDate: "",
              });
              setGoalFormOpen(true);
            }}
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            Hedef Ekle
          </Button>
        </div>

        {goalFormOpen ? (
          <Card className="border-accent/40">
            <CardHeader>
              <h3 className="text-base font-semibold">
                {editingGoal ? "Tasarruf Hedefini Güncelle" : "Yeni Tasarruf Hedefi"}
              </h3>
            </CardHeader>
            <CardContent>
              <form
                onSubmit={(e) => {
                  void onSaveGoal(e);
                }}
                noValidate
                className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5"
              >
                <div className="space-y-1.5 lg:col-span-2">
                  <Label htmlFor="g-title">Hedef Başlığı</Label>
                  <Input
                    id="g-title"
                    placeholder="Örn. 3 Aylık Acil Durum Fonu"
                    {...goalForm.register("title")}
                  />
                  {goalForm.formState.errors.title ? (
                    <p role="alert" className="text-xs text-destructive">
                      {goalForm.formState.errors.title.message}
                    </p>
                  ) : null}
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="g-target">Hedef Tutar</Label>
                  <Input
                    id="g-target"
                    inputMode="decimal"
                    placeholder="20.000,00"
                    {...goalForm.register("targetText")}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="g-current">Mevcut Birikim</Label>
                  <Input
                    id="g-current"
                    inputMode="decimal"
                    placeholder="0,00"
                    {...goalForm.register("currentText")}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="g-date">Hedef Tarihi</Label>
                  <Input id="g-date" type="date" {...goalForm.register("targetDate")} />
                </div>
                <div className="flex items-end justify-between gap-2 sm:col-span-2 lg:col-span-5">
                  <select
                    aria-label="Hedef para birimi"
                    className="h-9 rounded-md border border-input bg-card px-2.5 text-xs"
                    {...goalForm.register("currency")}
                  >
                    {CURRENCY_OPTIONS.map((o) => (
                      <option key={o.value} value={o.value}>
                        {o.label}
                      </option>
                    ))}
                  </select>
                  <div className="flex gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setGoalFormOpen(false)}
                    >
                      Vazgeç
                    </Button>
                    <Button type="submit" variant="accent" size="sm" disabled={savingGoal}>
                      {savingGoal ? (
                        <>
                          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                          Kaydediliyor...
                        </>
                      ) : (
                        "Kaydet"
                      )}
                    </Button>
                  </div>
                </div>
              </form>
            </CardContent>
          </Card>
        ) : null}

        {loading ? (
          <Card className="animate-pulse">
            <CardContent className="h-32 p-6" />
          </Card>
        ) : goals.length === 0 ? (
          <EmptyState
            icon={Target}
            title="Henüz tasarruf hedefi eklenmemiş"
            description="Bir hedef oluşturarak aylık gerekli birikim tutarını ve kalan miktarı sunucu tarafında hesaplatabilirsiniz."
          />
        ) : (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
            {goals.map((goal) => {
              const progress = summary?.goal_progress.find((gp) => gp.title === goal.title);
              const pct = progress?.progress_percent ?? null;

              return (
                <Card key={goal.id}>
                  <CardHeader className="pb-2">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <CardTitle className="truncate text-base">{goal.title}</CardTitle>
                        <CardDescription>
                          Hedef Tarih: {formatDateTr(goal.target_date)}
                        </CardDescription>
                      </div>
                      <div className="flex shrink-0 gap-1">
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          className="h-8 w-8"
                          aria-label={`${goal.title} hedefini düzenle`}
                          onClick={() => {
                            setEditingGoal(goal);
                            goalForm.reset({
                              title: goal.title,
                              targetText: formatMinorToTurkishInput(goal.target_minor),
                              currentText: formatMinorToTurkishInput(goal.current_minor),
                              currency: goal.currency,
                              targetDate: goal.target_date?.slice(0, 10) ?? "",
                            });
                            setGoalFormOpen(true);
                          }}
                        >
                          <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                        </Button>
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          className="h-8 w-8 text-destructive hover:bg-red-50"
                          aria-label={`${goal.title} hedefini sil`}
                          onClick={() =>
                            setDeleteTarget({ kind: "goal", id: goal.id, label: goal.title })
                          }
                        >
                          <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                        </Button>
                      </div>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    <div className="flex items-center justify-between text-xs tabular-nums">
                      <span className="font-medium text-foreground">
                        {formatMinorCurrency(goal.current_minor, goal.currency)}
                      </span>
                      <span className="text-muted-foreground">
                        / {formatMinorCurrency(goal.target_minor, goal.currency)}
                      </span>
                    </div>

                    <div
                      className="h-2.5 w-full overflow-hidden rounded-full bg-secondary"
                      role="progressbar"
                      aria-valuenow={Math.round(clampPercentForBar(pct))}
                      aria-valuemin={0}
                      aria-valuemax={100}
                      aria-label={`${goal.title} tamamlanma oranı`}
                    >
                      <div
                        className="h-full rounded-full bg-teal-600 transition-all"
                        style={{ width: `${clampPercentForBar(pct)}%` }}
                      />
                    </div>

                    <div className="space-y-1 text-xs text-muted-foreground">
                      <div className="flex justify-between">
                        <span>İlerleme</span>
                        <span className="font-semibold text-foreground tabular-nums">
                          {formatPercentTr(pct)}
                        </span>
                      </div>
                      {progress ? (
                        <>
                          <div className="flex justify-between">
                            <span>Kalan Tutar</span>
                            <span className="font-medium text-foreground tabular-nums">
                              {formatMinorCurrency(progress.remaining_minor, goal.currency)}
                            </span>
                          </div>
                          {progress.required_monthly_minor !== null ? (
                            <div className="flex justify-between">
                              <span>Gerekli Aylık Birikim</span>
                              <span className="font-semibold text-teal-700 tabular-nums">
                                {formatMinorCurrency(progress.required_monthly_minor, goal.currency)}
                              </span>
                            </div>
                          ) : null}
                        </>
                      ) : null}
                    </div>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        )}
      </section>

      <DisclaimerBanner />

      <DialogConfirm
        open={deleteTarget !== null}
        title={deleteTarget?.kind === "budget" ? "Bütçeyi Silmeyi Onayla" : "Hedefi Silmeyi Onayla"}
        description={
          deleteTarget
            ? `"${deleteTarget.label}" kaydını silmek istediğinize emin misiniz? Bu işlem geri alınamaz.`
            : ""
        }
        confirmLabel="Evet, Sil"
        variant="destructive"
        isPending={isDeleting}
        onConfirm={() => void handleConfirmDelete()}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
