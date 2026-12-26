"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Download, FileBarChart2, FilePlus2, Loader2, RefreshCw, Sparkles, Trash2 } from "lucide-react";
import type { CurrencyCode, ReportRecordDTO } from "@ai-finance/shared-contracts";
import { AuthAlert } from "@/components/auth/auth-alert";
import { AiGeneratedBadge, DisclaimerBanner } from "@/components/ui/ai-badge";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { DialogConfirm } from "@/components/ui/dialog-confirm";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiDownloadBlob, apiFetch, ApiClientError, triggerBrowserDownload } from "@/lib/api/client";
import { CURRENCY_OPTIONS } from "@/lib/auth/schemas";
import { formatDateTimeTr, formatDateTr, getCurrentPeriodBounds } from "@/lib/finance/format";
import { cn } from "@/lib/utils";

interface ReportsViewProps {
  defaultCurrency: CurrencyCode;
}

export function ReportsView({ defaultCurrency }: ReportsViewProps) {
  const bounds = getCurrentPeriodBounds();
  const [reports, setReports] = useState<ReportRecordDTO[]>([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const [title, setTitle] = useState(`Aylık Finans Raporu (${bounds.start})`);
  const [periodStart, setPeriodStart] = useState(bounds.start);
  const [periodEnd, setPeriodEnd] = useState(bounds.end);
  const [currency, setCurrency] = useState<CurrencyCode>(defaultCurrency);
  const [isGenerating, setIsGenerating] = useState(false);

  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const [reportToDelete, setReportToDelete] = useState<ReportRecordDTO | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  const [refreshTick, setRefreshTick] = useState(0);

  const loadReports = useCallback(() => {
    setLoading(true);
    setErrorMsg(null);
    setRefreshTick((tick) => tick + 1);
  }, []);

  useEffect(() => {
    let active = true;
    apiFetch<ReportRecordDTO[]>("/api/v1/reports")
      .then((data) => {
        if (!active) return;
        setReports(Array.isArray(data) ? data : []);
        setErrorMsg(null);
      })
      .catch((error: unknown) => {
        if (!active) return;
        setErrorMsg(
          error instanceof ApiClientError ? error.message : "Rapor geçmişi yüklenemedi.",
        );
        setReports([]);
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [refreshTick]);

  const handleGenerate = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (title.trim().length < 2) {
      setErrorMsg("Lütfen en az 2 karakterlik bir rapor başlığı girin.");
      return;
    }

    setIsGenerating(true);
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const created = await apiFetch<ReportRecordDTO>("/api/v1/reports", {
        method: "POST",
        body: JSON.stringify({
          title: title.trim(),
          period_start: periodStart || null,
          period_end: periodEnd || null,
          currency,
        }),
      });
      setSuccessMsg(`"${created.title}" PDF raporu oluşturuldu.`);
      loadReports();
    } catch (error) {
      setErrorMsg(
        error instanceof ApiClientError ? error.message : "PDF rapor oluşturulamadı.",
      );
    } finally {
      setIsGenerating(false);
    }
  };

  const handleDownload = async (report: ReportRecordDTO) => {
    setDownloadingId(report.id);
    setErrorMsg(null);
    try {
      const { blob, filename } = await apiDownloadBlob(`/api/v1/reports/${report.id}/download`);
      triggerBrowserDownload(blob, filename ?? `${report.title}.pdf`);
      setSuccessMsg(`"${report.title}" indirildi.`);
    } catch (error) {
      setErrorMsg(
        error instanceof ApiClientError ? error.message : "PDF rapor indirilemedi.",
      );
    } finally {
      setDownloadingId(null);
    }
  };

  const handleConfirmDelete = async () => {
    if (!reportToDelete) {
      return;
    }
    setIsDeleting(true);
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      await apiFetch(`/api/v1/reports/${reportToDelete.id}`, { method: "DELETE" });
      setSuccessMsg(`"${reportToDelete.title}" raporu silindi.`);
      setReportToDelete(null);
      loadReports();
    } catch (error) {
      setErrorMsg(error instanceof ApiClientError ? error.message : "Rapor silinemedi.");
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:px-6 lg:px-8">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-bold tracking-tight text-foreground sm:text-3xl">
              Raporlar
            </h1>
            <AiGeneratedBadge />
          </div>
          <p className="text-sm text-muted-foreground">
            Deterministik hesap özetlerinden Türkçe PDF rapor üretin ve güvenli BFF üzerinden
            indirin.
          </p>
        </div>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={loadReports}
          disabled={loading}
        >
          <RefreshCw className={cn("h-4 w-4", loading && "animate-spin")} aria-hidden="true" />
          Yenile
        </Button>
      </div>

      {errorMsg ? <AuthAlert variant="error" message={errorMsg} /> : null}
      {successMsg ? <AuthAlert variant="success" message={successMsg} /> : null}

      {/* Create Report Card */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Yeni Türkçe PDF Rapor Oluştur</CardTitle>
          <CardDescription>
            Seçtiğiniz tarih aralığı ve para birimine ait finans özetini PDF olarak oluşturur.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form
            onSubmit={(e) => {
              void handleGenerate(e);
            }}
            className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5"
          >
            <div className="space-y-1.5 lg:col-span-2">
              <Label htmlFor="rep-title">Rapor Başlığı</Label>
              <Input
                id="rep-title"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                disabled={isGenerating}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="rep-start">Başlangıç</Label>
              <Input
                id="rep-start"
                type="date"
                value={periodStart}
                onChange={(e) => setPeriodStart(e.target.value)}
                disabled={isGenerating}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="rep-end">Bitiş</Label>
              <Input
                id="rep-end"
                type="date"
                value={periodEnd}
                onChange={(e) => setPeriodEnd(e.target.value)}
                disabled={isGenerating}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="rep-curr">Para Birimi</Label>
              <select
                id="rep-curr"
                value={currency}
                onChange={(e) => setCurrency(e.target.value as CurrencyCode)}
                disabled={isGenerating}
                className="flex h-10 w-full rounded-md border border-input bg-card px-3 text-sm"
              >
                {CURRENCY_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.value}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex justify-end sm:col-span-2 lg:col-span-5">
              <Button type="submit" variant="accent" disabled={isGenerating}>
                {isGenerating ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                    PDF Oluşturuluyor...
                  </>
                ) : (
                  <>
                    <FilePlus2 className="h-4 w-4" aria-hidden="true" />
                    PDF Rapor Üret
                  </>
                )}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Report History */}
      {loading ? (
        <Card className="animate-pulse">
          <CardContent className="space-y-3 p-6">
            {Array.from({ length: 3 }).map((_, idx) => (
              <div key={idx} className="h-12 w-full rounded bg-muted" />
            ))}
          </CardContent>
        </Card>
      ) : reports.length === 0 ? (
        <EmptyState
          icon={FileBarChart2}
          title="Henüz oluşturulmuş rapor bulunmuyor"
          description="Yukarıdaki formdan yeni bir PDF rapor üretebilir veya AI Asistan analiz sonucundan tek tıkla rapor oluşturabilirsiniz."
          action={
            <Link href="/asistan" className={buttonVariants({ variant: "outline" })}>
              <Sparkles className="h-4 w-4" aria-hidden="true" />
              AI Asistan&apos;a Git
            </Link>
          }
        />
      ) : (
        <Card>
          <CardHeader>
            <h2 className="text-base font-semibold text-foreground">Rapor Geçmişi</h2>
          </CardHeader>
          <CardContent className="p-0">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[680px] text-left text-sm">
                <thead>
                  <tr className="border-b border-border bg-muted/40 text-xs font-semibold text-muted-foreground">
                    <th className="px-4 py-3">Başlık</th>
                    <th className="px-4 py-3">Dönem</th>
                    <th className="px-4 py-3">Para Birimi</th>
                    <th className="px-4 py-3">Oluşturulma</th>
                    <th className="px-4 py-3 text-right">İşlemler</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {reports.map((report) => (
                    <tr key={report.id} className="hover:bg-muted/20">
                      <td className="px-4 py-3">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-medium text-foreground">{report.title}</span>
                          {report.job_id ? <Badge variant="ai">AI Analizi</Badge> : null}
                        </div>
                      </td>
                      <td className="px-4 py-3 text-xs text-muted-foreground tabular-nums">
                        {report.period_start || report.period_end
                          ? `${formatDateTr(report.period_start)} – ${formatDateTr(report.period_end)}`
                          : "—"}
                      </td>
                      <td className="px-4 py-3">
                        <Badge variant="outline">{report.currency}</Badge>
                      </td>
                      <td className="px-4 py-3 text-xs text-muted-foreground tabular-nums">
                        {formatDateTimeTr(report.created_at)}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-2">
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            disabled={downloadingId === report.id}
                            onClick={() => void handleDownload(report)}
                          >
                            {downloadingId === report.id ? (
                              <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                            ) : (
                              <Download className="h-3.5 w-3.5" aria-hidden="true" />
                            )}
                            PDF İndir
                          </Button>
                          <Button
                            type="button"
                            variant="ghost"
                            size="icon"
                            className="h-8 w-8 text-destructive hover:bg-red-50"
                            aria-label={`${report.title} raporunu sil`}
                            onClick={() => setReportToDelete(report)}
                          >
                            <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                          </Button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}

      <DisclaimerBanner />

      <DialogConfirm
        open={reportToDelete !== null}
        title="Raporu Silmeyi Onayla"
        description={
          reportToDelete
            ? `"${reportToDelete.title}" raporunu kalıcı olarak silmek istediğinize emin misiniz?`
            : ""
        }
        confirmLabel="Evet, Sil"
        variant="destructive"
        isPending={isDeleting}
        onConfirm={() => void handleConfirmDelete()}
        onCancel={() => setReportToDelete(null)}
      />
    </div>
  );
}
