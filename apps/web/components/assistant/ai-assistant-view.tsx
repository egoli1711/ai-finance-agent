"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { zodResolver } from "@hookform/resolvers/zod";
import {
  AlertTriangle,
  CheckCircle2,
  Clock3,
  FileDown,
  HelpCircle,
  Loader2,
  PauseCircle,
  Save,
  ShieldAlert,
  Sparkles,
  Square,
  ThumbsDown,
  ThumbsUp,
  XCircle,
} from "lucide-react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";
import type {
  AnalysisJobDTO,
  CriticStatus,
  CurrencyCode,
  ExtractedItemDTO,
  RecommendationStatus,
  ReportRecordDTO,
  RiskSeverity,
} from "@ai-finance/shared-contracts";
import { AuthAlert } from "@/components/auth/auth-alert";
import { AiGeneratedBadge, DisclaimerBanner } from "@/components/ui/ai-badge";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { DialogConfirm } from "@/components/ui/dialog-confirm";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { apiFetch, ApiClientError } from "@/lib/api/client";
import { CURRENCY_OPTIONS } from "@/lib/auth/schemas";
import {
  DIFFICULTY_LABELS_TR,
  formatPercentTr,
  getCategoryLabelTr,
  getCurrentPeriodBounds,
  RECOMMENDATION_STATUS_LABELS_TR,
  RISK_SEVERITY_LABELS_TR,
  TX_TYPE_LABELS_TR,
} from "@/lib/finance/format";
import { cn, formatMinorCurrency } from "@/lib/utils";

const analysisInputSchema = z.object({
  text: z
    .string()
    .trim()
    .min(10, "Lütfen analiz edilecek en az 10 karakterlik finansal açıklama girin.")
    .max(4000, "Metin en fazla 4.000 karakter olabilir."),
  periodStart: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, "Başlangıç tarihi GG.AA.YYYY biçiminde olmalıdır."),
  periodEnd: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, "Bitiş tarihi GG.AA.YYYY biçiminde olmalıdır."),
  currency: z.enum(["TRY", "USD", "EUR", "GBP"]),
});

type AnalysisFormValues = z.infer<typeof analysisInputSchema>;

interface PipelineStage {
  key: string;
  label: string;
  description: string;
}

const PIPELINE_STAGES: readonly PipelineStage[] = [
  { key: "extraction", label: "Çıkarım (Extraction)", description: "Gelir/gider kalemleri ayıklanır" },
  { key: "categorization", label: "Kategorilendirme", description: "16 Türkçe kategoriye eşlenir" },
  { key: "finance_engine", label: "Finance Engine", description: "Deterministik Decimal hesaplar" },
  { key: "analysis", label: "Analiz (Analysis)", description: "Harcama eğilimleri yorumlanır" },
  { key: "risk", label: "Risk Tespiti", description: "Kanıta dayalı dikkat sinyalleri" },
  { key: "savings", label: "Tasarruf Koçu", description: "Ölçülebilir tasarruf önerileri" },
  { key: "critic", label: "Kalite Kontrol (Critic)", description: "Sayısal tutarlılık denetimi" },
  { key: "report", label: "Rapor Özeti", description: "Türkçe yönetici özeti üretilir" },
] as const;

const SYNTHETIC_EXAMPLES: readonly {
  id: string;
  label: string;
  badge: string;
  text: string;
  currency: CurrencyCode;
}[] = [
  {
    id: "spec-52k",
    label: "52.000 TL Tam Senaryo",
    badge: "Ana Örnek",
    currency: "TRY",
    text: "Aylık net gelirim 52.000 TL. Kiraya 15.000 TL, markete 6.500 TL, ulaşıma 2.000 TL, dışarıda yemeğe 3.000 TL harcadım. Kredi taksidim 5.000 TL. İki aboneliğe toplam 450 TL ödüyorum. Önümüzdeki üç ay içinde 20.000 TL biriktirmek istiyorum.",
  },
  {
    id: "decimal-tr",
    label: "Kuruşlu (1.250,50 TL) Örnek",
    badge: "Ondalık Test",
    currency: "TRY",
    text: "Bu ay maaşım 38.750,25 TL. Market alışverişi 1.250,50 TL, elektrik ve internet faturaları 1.480,75 TL, ulaşım kartı 620,00 TL, kahve ve dışarıda yemek 945,50 TL oldu.",
  },
  {
    id: "missing-currency",
    label: "Eksik Bilgi / Netleştirme",
    badge: "Soru Akışı",
    currency: "TRY",
    text: "Bu ay gelirimden sonra kiraya 12.000, markete 4.200 ödedim. Biraz da abonelik ve dışarıda yemek masrafım oldu.",
  },
] as const;

const RISK_VARIANT: Readonly<
  Record<RiskSeverity, "accent" | "success" | "warning" | "destructive">
> = {
  info: "accent",
  low: "success",
  medium: "warning",
  high: "destructive",
};

const CRITIC_STATUS_TR: Readonly<
  Record<CriticStatus, { label: string; variant: "success" | "warning" | "accent" }>
> = {
  approved: { label: "Kalite Kontrol Onaylı", variant: "success" },
  needs_revision: { label: "Gözden Geçirme Önerilir", variant: "warning" },
  needs_user_clarification: { label: "Kullanıcı Netleştirmesi Gerekli", variant: "accent" },
};

const MAX_POLL_ATTEMPTS = 40;
const POLL_INTERVAL_MS = 1500;

interface AiAssistantViewProps {
  defaultCurrency: CurrencyCode;
  aiConsentAccepted: boolean;
  initialJobId?: string;
}

export function AiAssistantView({
  defaultCurrency,
  aiConsentAccepted,
  initialJobId,
}: AiAssistantViewProps) {
  const bounds = getCurrentPeriodBounds();
  const [job, setJob] = useState<AnalysisJobDTO | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isPolling, setIsPolling] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Clarification answers
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const [isSendingClarifications, setIsSendingClarifications] = useState(false);

  // Extracted items selection & confirm-to-save
  const [selectedItemIds, setSelectedItemIds] = useState<Set<string>>(new Set());
  const [savedItemIds, setSavedItemIds] = useState<Set<string>>(new Set());
  const [confirmSaveOpen, setConfirmSaveOpen] = useState(false);
  const [isSavingItems, setIsSavingItems] = useState(false);

  // Recommendation statuses
  const [recStatusOverrides, setRecStatusOverrides] = useState<Record<string, RecommendationStatus>>({});
  const [updatingRecKey, setUpdatingRecKey] = useState<string | null>(null);

  // PDF report creation
  const [isGeneratingReport, setIsGeneratingReport] = useState(false);
  const [createdReportId, setCreatedReportId] = useState<string | null>(null);

  // Active polling job id (declarative React 19 polling effect)
  const [pollingJobId, setPollingJobId] = useState<string | null>(initialJobId ?? null);

  const {
    register,
    control,
    handleSubmit,
    setValue,
    formState: { errors },
  } = useForm<AnalysisFormValues>({
    resolver: zodResolver(analysisInputSchema),
    defaultValues: {
      text: "",
      periodStart: bounds.start,
      periodEnd: bounds.end,
      currency: defaultCurrency,
    },
  });

  const textValue = useWatch({ control, name: "text" }) ?? "";

  const syncSelectableItems = useCallback((nextJob: AnalysisJobDTO) => {
    const selectable = new Set<string>();
    for (const item of nextJob.extracted_items) {
      if (
        item.type !== "saving_goal" &&
        item.amount_minor !== null &&
        item.amount_minor >= 0 &&
        !item.duplicate_candidate
      ) {
        selectable.add(item.item_id);
      }
    }
    setSelectedItemIds(selectable);
  }, []);

  useEffect(() => {
    if (!pollingJobId) {
      return;
    }

    let cancelled = false;
    let attempts = 0;
    let timer: ReturnType<typeof setTimeout> | null = null;

    const runPoll = async () => {
      if (cancelled) {
        return;
      }
      attempts += 1;
      if (attempts > MAX_POLL_ATTEMPTS) {
        setIsPolling(false);
        setPollingJobId(null);
        setErrorMsg(
          "Analiz yanıtı beklenenden uzun sürdü. Daha sonra sayfa yenilenerek durum kontrol edilebilir.",
        );
        return;
      }

      try {
        const updated = await apiFetch<AnalysisJobDTO>(`/api/v1/analysis/${pollingJobId}`);
        if (cancelled) {
          return;
        }
        setJob(updated);
        if (updated.status === "queued" || updated.status === "running") {
          setIsPolling(true);
          timer = setTimeout(() => {
            void runPoll();
          }, POLL_INTERVAL_MS);
        } else {
          setIsPolling(false);
          setPollingJobId(null);
          if (updated.status === "completed") {
            syncSelectableItems(updated);
          }
          if (updated.status === "failed") {
            setErrorMsg(
              updated.errors[0]?.message ?? "Analiz iş akışı başarısız oldu. Lütfen tekrar deneyin.",
            );
          }
        }
      } catch (error) {
        if (cancelled) {
          return;
        }
        setIsPolling(false);
        setPollingJobId(null);
        setErrorMsg(
          error instanceof ApiClientError
            ? error.message
            : "Analiz durumu sorgulanırken bağlantı hatası oluştu.",
        );
      }
    };

    void runPoll();

    return () => {
      cancelled = true;
      if (timer) {
        clearTimeout(timer);
      }
    };
  }, [pollingJobId, syncSelectableItems]);

  const onSubmit = handleSubmit(async (values) => {
    setPollingJobId(null);
    setErrorMsg(null);
    setSuccessMsg(null);
    setCreatedReportId(null);
    setSavedItemIds(new Set());
    setRecStatusOverrides({});
    setAnswers({});
    setIsSubmitting(true);

    try {
      const created = await apiFetch<AnalysisJobDTO>("/api/v1/analysis", {
        method: "POST",
        body: JSON.stringify({
          raw_text: values.text,
          period_start: values.periodStart || null,
          period_end: values.periodEnd || null,
          currency: values.currency,
          save_extracted_transactions: false,
        }),
      });

      setJob(created);
      if (created.status === "queued" || created.status === "running") {
        setIsPolling(true);
        setPollingJobId(created.job_id);
      } else if (created.status === "completed") {
        syncSelectableItems(created);
      } else if (created.status === "failed") {
        setErrorMsg(created.errors[0]?.message ?? "Analiz tamamlanamadı.");
      }
    } catch (error) {
      setErrorMsg(
        error instanceof ApiClientError
          ? error.message
          : "Analiz başlatılırken beklenmeyen bir hata oluştu.",
      );
    } finally {
      setIsSubmitting(false);
    }
  });

  const handleCancel = async () => {
    if (!job) {
      return;
    }
    setPollingJobId(null);
    try {
      const cancelled = await apiFetch<AnalysisJobDTO>(`/api/v1/analysis/${job.job_id}/cancel`, {
        method: "POST",
      });
      setJob(cancelled);
      setIsPolling(false);
      setSuccessMsg("Analiz işi iptal edildi.");
    } catch (error) {
      setErrorMsg(
        error instanceof ApiClientError ? error.message : "Analiz iptal edilemedi.",
      );
    }
  };

  const handleSubmitClarifications = async () => {
    if (!job) {
      return;
    }
    const payloadAnswers = job.clarification_questions.map((question, idx) => ({
      question,
      answer: (answers[idx] ?? "").trim(),
    }));
    if (payloadAnswers.some((entry) => entry.answer.length === 0)) {
      setErrorMsg("Lütfen devam etmek için tüm netleştirme sorularını yanıtlayın.");
      return;
    }

    setErrorMsg(null);
    setSuccessMsg(null);
    setIsSendingClarifications(true);

    try {
      const updated = await apiFetch<AnalysisJobDTO>(
        `/api/v1/analysis/${job.job_id}/clarifications`,
        {
          method: "POST",
          body: JSON.stringify({
            answers: payloadAnswers.map((a) => `${a.question}: ${a.answer}`),
          }),
        },
      );
      setJob(updated);
      if (updated.status === "queued" || updated.status === "running") {
        setIsPolling(true);
        setPollingJobId(updated.job_id);
      } else if (updated.status === "completed") {
        syncSelectableItems(updated);
        setSuccessMsg("Netleştirme bilgileriniz işlendi ve analiz tamamlandı.");
      }
    } catch (error) {
      setErrorMsg(
        error instanceof ApiClientError
          ? error.message
          : "Netleştirme yanıtları gönderilemedi.",
      );
    } finally {
      setIsSendingClarifications(false);
    }
  };

  const toggleItemSelection = (itemId: string) => {
    setSelectedItemIds((prev) => {
      const next = new Set(prev);
      if (next.has(itemId)) {
        next.delete(itemId);
      } else {
        next.add(itemId);
      }
      return next;
    });
  };

  const selectableExtractedItems: ExtractedItemDTO[] = (job?.extracted_items ?? []).filter(
    (item) =>
      item.type !== "saving_goal" &&
      item.amount_minor !== null &&
      item.amount_minor >= 0 &&
      !savedItemIds.has(item.item_id),
  );

  const selectedToSave = selectableExtractedItems.filter((item) =>
    selectedItemIds.has(item.item_id),
  );

  const handleConfirmSaveItems = async () => {
    if (!job || selectedToSave.length === 0) {
      setConfirmSaveOpen(false);
      return;
    }

    setIsSavingItems(true);
    setErrorMsg(null);
    setSuccessMsg(null);

    const newlySaved = new Set<string>(savedItemIds);
    let savedCount = 0;
    let failedCount = 0;

    for (const item of selectedToSave) {
      if (item.amount_minor === null || item.type === "saving_goal") {
        continue;
      }
      try {
        await apiFetch("/api/v1/transactions", {
          method: "POST",
          body: JSON.stringify({
            type: item.type,
            description: item.description,
            amount_minor: item.amount_minor,
            currency: item.currency ?? job.currency,
            occurred_at: item.occurred_date ?? job.period_start ?? bounds.start,
            category_slug: item.category_slug ?? "diger",
            is_approximate: item.is_approximate,
            source: "ai_extraction",
          }),
        });
        newlySaved.add(item.item_id);
        savedCount += 1;
      } catch {
        failedCount += 1;
      }
    }

    setSavedItemIds(newlySaved);
    setSelectedItemIds(new Set());
    setIsSavingItems(false);
    setConfirmSaveOpen(false);

    if (savedCount > 0 && failedCount === 0) {
      setSuccessMsg(`${savedCount} işlem onayınızla hesabınıza kaydedildi.`);
    } else if (savedCount > 0 && failedCount > 0) {
      setSuccessMsg(`${savedCount} işlem kaydedildi; ${failedCount} işlem kaydedilemedi.`);
    } else {
      setErrorMsg("Seçili işlemler kaydedilemedi. Lütfen bağlantınızı kontrol edip tekrar deneyin.");
    }
  };

  const handleRecommendationAction = async (
    recId: string | undefined,
    fallbackKey: string,
    nextStatus: RecommendationStatus,
  ) => {
    if (!recId) {
      setErrorMsg("Bu önerinin sunucu kimliği bulunamadığı için durumu güncellenemedi.");
      return;
    }
    setUpdatingRecKey(fallbackKey);
    setErrorMsg(null);
    try {
      await apiFetch(`/api/v1/recommendations/${recId}`, {
        method: "PATCH",
        body: JSON.stringify({ user_status: nextStatus }),
      });
      setRecStatusOverrides((prev) => ({ ...prev, [fallbackKey]: nextStatus }));
      setSuccessMsg(
        `Öneri durumu "${RECOMMENDATION_STATUS_LABELS_TR[nextStatus]}" olarak güncellendi.`,
      );
    } catch (error) {
      setErrorMsg(
        error instanceof ApiClientError
          ? error.message
          : "Öneri durumu güncellenemedi.",
      );
    } finally {
      setUpdatingRecKey(null);
    }
  };

  const handleGeneratePdfReport = async () => {
    if (!job) {
      return;
    }
    setIsGeneratingReport(true);
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const report = await apiFetch<ReportRecordDTO>("/api/v1/reports", {
        method: "POST",
        body: JSON.stringify({
          job_id: job.job_id,
          title: `AI Finans Analiz Raporu (${job.period_start ?? bounds.start})`,
          period_start: job.period_start,
          period_end: job.period_end,
          currency: job.currency,
        }),
      });
      setCreatedReportId(report.id);
      setSuccessMsg("PDF raporunuz oluşturuldu. Raporlar sayfasından indirebilirsiniz.");
    } catch (error) {
      setErrorMsg(
        error instanceof ApiClientError
          ? error.message
          : "PDF rapor oluşturulamadı.",
      );
    } finally {
      setIsGeneratingReport(false);
    }
  };

  const getStageState = (stageKey: string): "completed" | "running" | "failed" | "pending" => {
    if (!job) {
      return "pending";
    }
    const matchingTrace = job.traces.find((t) =>
      t.agent_name.toLowerCase().includes(stageKey.toLowerCase()),
    );
    if (matchingTrace) {
      const st = matchingTrace.status.toLowerCase();
      if (st === "ok" || st === "completed" || st === "success") {
        return "completed";
      }
      if (st === "error" || st === "failed") {
        return "failed";
      }
      return "running";
    }

    if (job.status === "completed") {
      return "completed";
    }
    if (job.status === "needs_input" && stageKey === "extraction") {
      return "completed";
    }
    if (isPolling || isSubmitting) {
      return "running";
    }
    return "pending";
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:px-6 lg:px-8">
      <div className="space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="text-2xl font-bold tracking-tight text-foreground sm:text-3xl">
            AI Finans Asistanı
          </h1>
          <AiGeneratedBadge />
        </div>
        <p className="text-sm text-muted-foreground">
          Serbest Türkçe finans metninizi 7 ajanlı analiz hattına gönderin; deterministik hesaplama
          sonrası açık onayınızla kaydedin.
        </p>
      </div>

      {/* Mandatory Free Tier Synthetic Data Privacy Warning */}
      <div
        role="note"
        aria-label="Google AI Studio Free Tier gizlilik uyarısı"
        className="rounded-xl border border-warning-border bg-warning-surface p-4 text-sm text-warning"
      >
        <div className="flex items-start gap-3">
          <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
          <div className="space-y-1">
            <p className="font-semibold">
              Google AI Studio Free Tier — Yalnızca Sentetik Veri Uyarısı
            </p>
            <p className="leading-relaxed">
              Ücretsiz eğitim sürümünde lütfen yalnızca sentetik veya anonim örnek veriler girin.
              Gerçek banka hesap numarası, IBAN, kredi kartı numarası veya T.C. kimlik bilgisi
              paylaşmayın.{" "}
              {!aiConsentAccepted ? (
                <Link
                  href="/ayarlar"
                  className="font-semibold underline underline-offset-2 hover:opacity-80"
                >
                  Ayarlar sayfasından KVKK / AI veri işleme onayınızı güncelleyebilirsiniz.
                </Link>
              ) : null}
            </p>
          </div>
        </div>
      </div>

      {errorMsg ? <AuthAlert variant="error" message={errorMsg} /> : null}
      {successMsg ? (
        <AuthAlert
          variant="success"
          message={successMsg}
        />
      ) : null}

      {/* Input Form */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Finansal Metin Girişi</CardTitle>
          <CardDescription>
            Hızlıca denemek için sentetik senaryolardan birini seçebilir veya kendi örnek metninizi
            yazabilirsiniz.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          {/* 3 One-Click Synthetic Examples */}
          <div className="space-y-2">
            <p className="text-xs font-medium text-muted-foreground">
              Tek Tıkla Sentetik Örnek Senaryolar
            </p>
            <div className="flex flex-wrap gap-2">
              {SYNTHETIC_EXAMPLES.map((example) => (
                <Button
                  key={example.id}
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    setValue("text", example.text, { shouldValidate: true });
                    setValue("currency", example.currency, { shouldValidate: true });
                  }}
                  disabled={isSubmitting || isPolling}
                >
                  <Sparkles className="h-3.5 w-3.5 text-violet-700" aria-hidden="true" />
                  {example.label}
                  <span className="rounded bg-muted px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground">
                    {example.badge}
                  </span>
                </Button>
              ))}
            </div>
          </div>

          <form
            onSubmit={(event) => {
              void onSubmit(event);
            }}
            noValidate
            className="space-y-4"
          >
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <Label htmlFor="assistant-text">Finansal Açıklama (Türkçe)</Label>
                <span className="text-xs text-muted-foreground tabular-nums">
                  {textValue.length} / 4.000
                </span>
              </div>
              <Textarea
                id="assistant-text"
                rows={5}
                placeholder="Örn. Aylık net gelirim 52.000 TL. Kiraya 15.000 TL, markete 6.500 TL harcadım..."
                disabled={isSubmitting || isPolling}
                aria-invalid={Boolean(errors.text)}
                {...register("text")}
              />
              {errors.text ? (
                <p role="alert" className="text-xs font-medium text-destructive">
                  {errors.text.message}
                </p>
              ) : null}
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <div className="space-y-1.5">
                <Label htmlFor="assistant-start">Dönem Başlangıcı</Label>
                <Input
                  id="assistant-start"
                  type="date"
                  disabled={isSubmitting || isPolling}
                  {...register("periodStart")}
                />
                {errors.periodStart ? (
                  <p role="alert" className="text-xs font-medium text-destructive">
                    {errors.periodStart.message}
                  </p>
                ) : null}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="assistant-end">Dönem Bitişi</Label>
                <Input
                  id="assistant-end"
                  type="date"
                  disabled={isSubmitting || isPolling}
                  {...register("periodEnd")}
                />
                {errors.periodEnd ? (
                  <p role="alert" className="text-xs font-medium text-destructive">
                    {errors.periodEnd.message}
                  </p>
                ) : null}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="assistant-currency">Para Birimi</Label>
                <select
                  id="assistant-currency"
                  disabled={isSubmitting || isPolling}
                  className="flex h-10 w-full rounded-md border border-input bg-card px-3 py-2 text-sm text-foreground shadow-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50"
                  {...register("currency")}
                >
                  {CURRENCY_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4">
              <p className="text-xs text-muted-foreground">
                Hiçbir işlem siz açıkça onaylamadan veritabanına kaydedilmez.
              </p>

              <div className="flex items-center gap-2">
                {job && (job.status === "queued" || job.status === "running") ? (
                  <Button type="button" variant="outline" onClick={() => void handleCancel()}>
                    <Square className="h-3.5 w-3.5" aria-hidden="true" />
                    İptal Et
                  </Button>
                ) : null}
                <Button type="submit" variant="accent" disabled={isSubmitting || isPolling}>
                  {isSubmitting || isPolling ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      Analiz Çalışıyor...
                    </>
                  ) : (
                    <>
                      <Sparkles className="h-4 w-4" aria-hidden="true" />
                      Analizi Başlat
                    </>
                  )}
                </Button>
              </div>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* 7-Agent Pipeline Progress */}
      {job || isSubmitting ? (
        <Card>
          <CardHeader className="pb-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-semibold text-foreground">
                Çok Ajanlı Analiz Hattı (7 Ajan + Deterministik Motor)
              </h2>
              {job ? (
                <Badge
                  variant={
                    job.status === "completed"
                      ? "success"
                      : job.status === "failed" || job.status === "cancelled"
                        ? "destructive"
                        : job.status === "needs_input"
                          ? "warning"
                          : "accent"
                  }
                >
                  {job.status === "completed"
                    ? "Tamamlandı"
                    : job.status === "needs_input"
                      ? "Netleştirme Bekliyor"
                      : job.status === "failed"
                        ? "Başarısız"
                        : job.status === "cancelled"
                          ? "İptal Edildi"
                          : "İşleniyor"}
                </Badge>
              ) : null}
            </div>
            <CardDescription>
              Gizli akıl yürütme adımları gösterilmez; yalnızca ajan aşamaları ve doğrulama durumu
              izlenir.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <ol className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
              {PIPELINE_STAGES.map((stage, idx) => {
                const state = getStageState(stage.key);
                const trace = job?.traces.find((t) =>
                  t.agent_name.toLowerCase().includes(stage.key.toLowerCase()),
                );
                return (
                  <li
                    key={stage.key}
                    className={cn(
                      "rounded-lg border p-3 text-xs",
                      state === "completed" && "border-success/30 bg-success-surface/60",
                      state === "running" && "border-accent/40 bg-blue-50/70",
                      state === "failed" && "border-destructive/30 bg-red-50/70",
                      state === "pending" && "border-border bg-muted/30",
                    )}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-foreground">
                        {idx + 1}. {stage.label}
                      </span>
                      {state === "completed" ? (
                        <CheckCircle2 className="h-4 w-4 shrink-0 text-success" aria-hidden="true" />
                      ) : state === "running" ? (
                        <Loader2
                          className="h-4 w-4 shrink-0 animate-spin text-accent"
                          aria-hidden="true"
                        />
                      ) : state === "failed" ? (
                        <XCircle className="h-4 w-4 shrink-0 text-destructive" aria-hidden="true" />
                      ) : (
                        <Clock3 className="h-4 w-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                      )}
                    </div>
                    <p className="mt-1 text-muted-foreground">{stage.description}</p>
                    {trace ? (
                      <p className="mt-1 font-mono text-[10px] text-muted-foreground">
                        {trace.latency_ms} ms
                      </p>
                    ) : null}
                  </li>
                );
              })}
            </ol>
          </CardContent>
        </Card>
      ) : null}

      {/* Clarification Panel */}
      {job && job.status === "needs_input" && job.clarification_questions.length > 0 ? (
        <Card className="border-warning-border bg-warning-surface/40">
          <CardHeader>
            <div className="flex items-center gap-2">
              <HelpCircle className="h-5 w-5 text-warning" aria-hidden="true" />
              <h2 className="text-base font-semibold text-foreground">
                Devam Etmek İçin Ek Bilgi Gerekiyor
              </h2>
            </div>
            <CardDescription>
              Analiz doğruluğunu korumak adına belirsiz alanlar tahmin edilmez. Lütfen aşağıdaki
              soruları yanıtlayın.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {job.clarification_questions.map((question, idx) => (
              <div key={`${idx}-${question}`} className="space-y-1.5">
                <Label htmlFor={`clarification-${idx}`}>{question}</Label>
                <Input
                  id={`clarification-${idx}`}
                  value={answers[idx] ?? ""}
                  onChange={(e) =>
                    setAnswers((prev) => ({
                      ...prev,
                      [idx]: e.target.value,
                    }))
                  }
                  placeholder="Yanıtınızı yazın..."
                  disabled={isSendingClarifications}
                />
              </div>
            ))}
            <div className="flex justify-end">
              <Button
                type="button"
                variant="accent"
                disabled={isSendingClarifications}
                onClick={() => void handleSubmitClarifications()}
              >
                {isSendingClarifications ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                    Gönderiliyor...
                  </>
                ) : (
                  "Yanıtları Gönder ve Devam Et"
                )}
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {/* Analysis Result View */}
      {job && (job.status === "completed" || job.summary) ? (
        <div className="space-y-6">
          {/* Result Header & Summary */}
          <Card>
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-lg font-semibold text-foreground">Analiz Sonucu</h2>
                  <AiGeneratedBadge />
                  {job.quality?.critic_status ? (
                    <Badge variant={CRITIC_STATUS_TR[job.quality.critic_status].variant}>
                      {CRITIC_STATUS_TR[job.quality.critic_status].label}
                    </Badge>
                  ) : null}
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={isGeneratingReport}
                    onClick={() => void handleGeneratePdfReport()}
                  >
                    {isGeneratingReport ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                        Üretiliyor...
                      </>
                    ) : (
                      <>
                        <FileDown className="h-4 w-4" aria-hidden="true" />
                        PDF Rapor Oluştur
                      </>
                    )}
                  </Button>
                  {createdReportId ? (
                    <Link
                      href="/raporlar"
                      className={buttonVariants({ variant: "accent", size: "sm" })}
                    >
                      Raporlara Git
                    </Link>
                  ) : null}
                </div>
              </div>
              {job.report_summary ? (
                <p className="mt-2 rounded-lg border border-border bg-muted/35 p-4 text-sm leading-relaxed text-foreground">
                  {job.report_summary}
                </p>
              ) : null}
            </CardHeader>

            {job.summary ? (
              <CardContent>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  <div className="rounded-lg border border-border p-3.5">
                    <p className="text-xs text-muted-foreground">Toplam Gelir</p>
                    <p className="mt-1 text-lg font-bold text-success tabular-nums">
                      {formatMinorCurrency(job.summary.total_income_minor, job.currency)}
                    </p>
                  </div>
                  <div className="rounded-lg border border-border p-3.5">
                    <p className="text-xs text-muted-foreground">Toplam Gider</p>
                    <p className="mt-1 text-lg font-bold text-foreground tabular-nums">
                      {formatMinorCurrency(job.summary.total_expense_minor, job.currency)}
                    </p>
                  </div>
                  <div className="rounded-lg border border-border p-3.5">
                    <p className="text-xs text-muted-foreground">Net Nakit Akışı</p>
                    <p
                      className={cn(
                        "mt-1 text-lg font-bold tabular-nums",
                        job.summary.net_cashflow_minor < 0 ? "text-destructive" : "text-accent",
                      )}
                    >
                      {formatMinorCurrency(job.summary.net_cashflow_minor, job.currency)}
                    </p>
                  </div>
                  <div className="rounded-lg border border-border p-3.5">
                    <p className="text-xs text-muted-foreground">Tasarruf / Borç Oranı</p>
                    <p className="mt-1 text-sm font-semibold text-foreground tabular-nums">
                      Tasarruf: {formatPercentTr(job.summary.savings_rate_percent)}
                    </p>
                    <p className="text-sm font-semibold text-foreground tabular-nums">
                      Borç: {formatPercentTr(job.summary.debt_to_income_percent)}
                    </p>
                  </div>
                </div>
              </CardContent>
            ) : null}
          </Card>

          {/* Extracted Items with Confirm-to-Save */}
          {job.extracted_items.length > 0 ? (
            <Card>
              <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <h3 className="text-base font-semibold text-foreground">
                    Çıkarılan Kalemler (Onayınız Olmadan Kaydedilmez)
                  </h3>
                  <CardDescription>
                    Hesabınıza eklemek istediğiniz doğrulanmış gelir/gider satırlarını seçip
                    onaylayın.
                  </CardDescription>
                </div>
                <Button
                  type="button"
                  variant="accent"
                  size="sm"
                  disabled={selectedToSave.length === 0 || isSavingItems}
                  onClick={() => setConfirmSaveOpen(true)}
                >
                  <Save className="h-4 w-4" aria-hidden="true" />
                  Seçili İşlemleri Kaydet ({selectedToSave.length})
                </Button>
              </CardHeader>
              <CardContent>
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[640px] text-left text-sm">
                    <thead>
                      <tr className="border-b border-border text-xs font-medium text-muted-foreground">
                        <th className="py-2.5 pr-3">Seç</th>
                        <th className="py-2.5 pr-3">Açıklama</th>
                        <th className="py-2.5 pr-3">Tür</th>
                        <th className="py-2.5 pr-3">Kategori</th>
                        <th className="py-2.5 pr-3 text-right">Tutar</th>
                        <th className="py-2.5">Durum</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {job.extracted_items.map((item) => {
                        const isGoal = item.type === "saving_goal";
                        const isSaved = savedItemIds.has(item.item_id);
                        const canSelect = !isGoal && item.amount_minor !== null && !isSaved;
                        return (
                          <tr key={item.item_id} className={cn(isSaved && "bg-success-surface/35")}>
                            <td className="py-3 pr-3">
                              <input
                                type="checkbox"
                                checked={selectedItemIds.has(item.item_id)}
                                disabled={!canSelect}
                                onChange={() => toggleItemSelection(item.item_id)}
                                aria-label={`${item.description} işlemini kaydetmek için seç`}
                                className="h-4 w-4 rounded border-border accent-accent"
                              />
                            </td>
                            <td className="py-3 pr-3 font-medium text-foreground">
                              {item.description}
                              {item.is_approximate ? (
                                <span className="ml-1.5 text-xs text-muted-foreground">(yaklaşık)</span>
                              ) : null}
                            </td>
                            <td className="py-3 pr-3 text-xs">
                              {item.type === "saving_goal"
                                ? "Tasarruf Hedefi"
                                : TX_TYPE_LABELS_TR[item.type]}
                            </td>
                            <td className="py-3 pr-3 text-xs">
                              {getCategoryLabelTr(item.category_slug)}
                            </td>
                            <td className="py-3 pr-3 text-right font-semibold tabular-nums">
                              {item.amount_minor !== null
                                ? formatMinorCurrency(item.amount_minor, item.currency ?? job.currency)
                                : "Belirsiz"}
                            </td>
                            <td className="py-3">
                              <div className="flex flex-wrap gap-1">
                                {isSaved ? (
                                  <Badge variant="success">Kaydedildi</Badge>
                                ) : item.duplicate_candidate ? (
                                  <Badge variant="warning">Olası Mükerrer</Badge>
                                ) : item.needs_review ? (
                                  <Badge variant="warning">Kontrol Edin</Badge>
                                ) : isGoal ? (
                                  <Badge variant="accent">Hedef</Badge>
                                ) : (
                                  <Badge variant="muted">Hazır</Badge>
                                )}
                              </div>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>
          ) : null}

          {/* Categories & Risks */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <h3 className="text-base font-semibold text-foreground">Kategori Dağılımı</h3>
              </CardHeader>
              <CardContent>
                {job.categories.length === 0 ? (
                  <p className="text-sm text-muted-foreground">Kategori kırılımı bulunmuyor.</p>
                ) : (
                  <table className="w-full text-left text-sm">
                    <thead>
                      <tr className="border-b border-border text-xs text-muted-foreground">
                        <th className="py-2 pr-2">Kategori</th>
                        <th className="py-2 pr-2 text-right">Adet</th>
                        <th className="py-2 pr-2 text-right">Pay</th>
                        <th className="py-2 text-right">Tutar</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {job.categories.map((cat) => (
                        <tr key={cat.category_slug}>
                          <td className="py-2.5 pr-2 font-medium text-foreground">
                            {getCategoryLabelTr(cat.category_slug)}
                          </td>
                          <td className="py-2.5 pr-2 text-right tabular-nums text-muted-foreground">
                            {cat.transaction_count}
                          </td>
                          <td className="py-2.5 pr-2 text-right tabular-nums text-muted-foreground">
                            {formatPercentTr(cat.share_percent)}
                          </td>
                          <td className="py-2.5 text-right font-semibold tabular-nums">
                            {formatMinorCurrency(cat.total_minor, job.currency)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <h3 className="text-base font-semibold text-foreground">
                  Kanıta Dayalı Risk Kartları
                </h3>
              </CardHeader>
              <CardContent>
                {job.risks.length === 0 ? (
                  <p className="rounded-lg bg-success-surface px-4 py-3 text-sm text-success">
                    Öne çıkan bir risk uyarısı tespit edilmedi.
                  </p>
                ) : (
                  <ul className="space-y-3">
                    {job.risks.map((risk) => (
                      <li
                        key={`${risk.code}-${risk.evidence}`}
                        className="rounded-lg border border-border bg-muted/25 p-3.5"
                      >
                        <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
                          <Badge variant={RISK_VARIANT[risk.severity]}>
                            <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                            {RISK_SEVERITY_LABELS_TR[risk.severity]}
                          </Badge>
                          <span className="font-mono text-[11px] text-muted-foreground">
                            {risk.evidence}
                          </span>
                        </div>
                        <p className="text-sm text-foreground">{risk.message_tr}</p>
                      </li>
                    ))}
                  </ul>
                )}
              </CardContent>
            </Card>
          </div>

          {/* Savings Recommendations */}
          {job.recommendations.length > 0 ? (
            <Card>
              <CardHeader>
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-base font-semibold text-foreground">Tasarruf Önerileri</h3>
                  <AiGeneratedBadge />
                </div>
                <CardDescription>
                  Önerileri kabul edebilir, reddedebilir veya erteleyebilirsiniz.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  {job.recommendations.map((rec, idx) => {
                    const key = rec.id ?? `rec-${idx}`;
                    const currentStatus = recStatusOverrides[key] ?? rec.user_status ?? "pending";
                    const isUpdating = updatingRecKey === key;

                    return (
                      <div
                        key={key}
                        className="flex flex-col justify-between gap-4 rounded-xl border border-border bg-card p-4 shadow-2xs"
                      >
                        <div className="space-y-2">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <h4 className="text-sm font-semibold text-foreground">{rec.title}</h4>
                            <Badge variant="outline">
                              Zorluk: {DIFFICULTY_LABELS_TR[rec.difficulty]}
                            </Badge>
                          </div>
                          <p className="text-xs leading-relaxed text-muted-foreground">
                            {rec.rationale}
                          </p>
                          <p className="rounded-md bg-muted/60 px-3 py-2 text-xs font-medium text-foreground">
                            Eylem: {rec.action}
                          </p>
                          <div className="flex flex-wrap items-center gap-2 text-xs">
                            {rec.estimated_impact_minor !== null ? (
                              <Badge variant="success">
                                Tahmini Etki:{" "}
                                {formatMinorCurrency(rec.estimated_impact_minor, job.currency)}
                              </Badge>
                            ) : null}
                            <Badge
                              variant={
                                currentStatus === "accepted"
                                  ? "success"
                                  : currentStatus === "rejected"
                                    ? "destructive"
                                    : currentStatus === "deferred"
                                      ? "warning"
                                      : "muted"
                              }
                            >
                              {RECOMMENDATION_STATUS_LABELS_TR[currentStatus]}
                            </Badge>
                          </div>
                        </div>

                        <div className="flex flex-wrap gap-2 border-t border-border pt-3">
                          <Button
                            type="button"
                            size="sm"
                            variant={currentStatus === "accepted" ? "accent" : "outline"}
                            disabled={isUpdating || !rec.id}
                            onClick={() =>
                              void handleRecommendationAction(rec.id, key, "accepted")
                            }
                          >
                            <ThumbsUp className="h-3.5 w-3.5" aria-hidden="true" />
                            Kabul Et
                          </Button>
                          <Button
                            type="button"
                            size="sm"
                            variant={currentStatus === "deferred" ? "secondary" : "outline"}
                            disabled={isUpdating || !rec.id}
                            onClick={() =>
                              void handleRecommendationAction(rec.id, key, "deferred")
                            }
                          >
                            <PauseCircle className="h-3.5 w-3.5" aria-hidden="true" />
                            Ertele
                          </Button>
                          <Button
                            type="button"
                            size="sm"
                            variant={currentStatus === "rejected" ? "destructive" : "outline"}
                            disabled={isUpdating || !rec.id}
                            onClick={() =>
                              void handleRecommendationAction(rec.id, key, "rejected")
                            }
                          >
                            <ThumbsDown className="h-3.5 w-3.5" aria-hidden="true" />
                            Reddet
                          </Button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </CardContent>
            </Card>
          ) : null}

          <DisclaimerBanner message={job.disclaimer || undefined} />
        </div>
      ) : null}

      {!job ? <DisclaimerBanner /> : null}

      <DialogConfirm
        open={confirmSaveOpen}
        title="Çıkarılan İşlemleri Kaydetmeyi Onayla"
        description={`Seçtiğiniz ${selectedToSave.length} adet AI tarafından çıkarılmış işlem hesabınıza eklenecektir. Devam etmeden önce tutar ve kategorilerin doğruluğunu kontrol ettiğinizi onaylayın.`}
        confirmLabel="Onayla ve Kaydet"
        variant="accent"
        isPending={isSavingItems}
        onConfirm={() => void handleConfirmSaveItems()}
        onCancel={() => setConfirmSaveOpen(false)}
      />
    </div>
  );
}
