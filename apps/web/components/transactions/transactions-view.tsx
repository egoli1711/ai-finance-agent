"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import {
  CheckCircle2,
  FileSpreadsheet,
  Loader2,
  Pencil,
  Plus,
  ReceiptText,
  RefreshCw,
  Search,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";
import type {
  CsvPreviewResponseDTO,
  CurrencyCode,
  TransactionRecord,
  TransactionType,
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
import { Textarea } from "@/components/ui/textarea";
import { apiFetch, ApiClientError } from "@/lib/api/client";
import { CURRENCY_OPTIONS } from "@/lib/auth/schemas";
import {
  CATEGORY_OPTIONS_TR,
  formatDateTr,
  formatMinorToTurkishInput,
  getCategoryLabelTr,
  parseTurkishAmountToMinor,
  TX_SOURCE_LABELS_TR,
  TX_TYPE_LABELS_TR,
} from "@/lib/finance/format";
import { cn, formatMinorCurrency } from "@/lib/utils";

const transactionFormSchema = z.object({
  type: z.enum(["income", "expense", "debt_payment", "saving"]),
  description: z
    .string()
    .trim()
    .min(2, "Açıklama en az 2 karakter olmalıdır.")
    .max(200, "Açıklama en fazla 200 karakter olabilir."),
  amountText: z
    .string()
    .trim()
    .min(1, "Tutar zorunludur.")
    .refine(
      (value) => {
        const parsed = parseTurkishAmountToMinor(value);
        return parsed !== null && parsed > 0;
      },
      "Geçerli Türkçe tutar girin (örn. 1.250,50 veya 52.000).",
    ),
  currency: z.enum(["TRY", "USD", "EUR", "GBP"]),
  occurredAt: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, "Geçerli bir tarih seçin."),
  categorySlug: z.string().min(1, "Lütfen bir kategori seçin."),
  isApproximate: z.boolean(),
});

type TransactionFormValues = z.infer<typeof transactionFormSchema>;

function todayIso(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function detectCsvHeaders(csvText: string): string[] {
  const firstLine = csvText.split(/\r?\n/).find((line) => line.trim().length > 0);
  if (!firstLine) {
    return [];
  }
  const delimiter = firstLine.includes(";") ? ";" : ",";
  return firstLine
    .split(delimiter)
    .map((h) => h.trim().replace(/^"|"$/g, ""))
    .filter((h) => h.length > 0);
}

interface TransactionsViewProps {
  defaultCurrency: CurrencyCode;
}

export function TransactionsView({ defaultCurrency }: TransactionsViewProps) {
  const [activeTab, setActiveTab] = useState<"list" | "csv">("list");

  // Transactions state
  const [transactions, setTransactions] = useState<TransactionRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Filters
  const [searchQuery, setSearchQuery] = useState("");
  const [typeFilter, setTypeFilter] = useState<string>("all");
  const [categoryFilter, setCategoryFilter] = useState<string>("all");
  const [currencyFilter, setCurrencyFilter] = useState<string>("all");

  // Add / Edit form state
  const [formOpen, setFormOpen] = useState(false);
  const [editingTx, setEditingTx] = useState<TransactionRecord | null>(null);
  const [isSavingTx, setIsSavingTx] = useState(false);

  // Delete confirm modal
  const [txToDelete, setTxToDelete] = useState<TransactionRecord | null>(null);
  const [isDeletingTx, setIsDeletingTx] = useState(false);

  // CSV Import state
  const [csvFilename, setCsvFilename] = useState("sentetik-islemler.csv");
  const [csvContent, setCsvContent] = useState("");
  const [csvCurrency, setCsvCurrency] = useState<CurrencyCode>(defaultCurrency);
  const [dateCol, setDateCol] = useState("tarih");
  const [descriptionCol, setDescriptionCol] = useState("aciklama");
  const [amountCol, setAmountCol] = useState("tutar");
  const [typeCol, setTypeCol] = useState("tur");
  const [categoryCol, setCategoryCol] = useState("kategori");
  const [detectedHeaders, setDetectedHeaders] = useState<string[]>([]);
  const [isPreviewingCsv, setIsPreviewingCsv] = useState(false);
  const [csvPreview, setCsvPreview] = useState<CsvPreviewResponseDTO | null>(null);
  const [confirmImportOpen, setConfirmImportOpen] = useState(false);
  const [isConfirmingImport, setIsConfirmingImport] = useState(false);

  const {
    register,
    control,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<TransactionFormValues>({
    resolver: zodResolver(transactionFormSchema),
    defaultValues: {
      type: "expense",
      description: "",
      amountText: "",
      currency: defaultCurrency,
      occurredAt: todayIso(),
      categorySlug: "market-gida",
      isApproximate: false,
    },
  });

  const watchedAmountText = useWatch({ control, name: "amountText" }) ?? "";
  const watchedCurrency = useWatch({ control, name: "currency" }) ?? defaultCurrency;
  const parsedAmountPreview = useMemo(
    () => parseTurkishAmountToMinor(watchedAmountText),
    [watchedAmountText],
  );

  const [refreshTick, setRefreshTick] = useState(0);

  const loadTransactions = useCallback(() => {
    setLoading(true);
    setErrorMsg(null);
    setRefreshTick((tick) => tick + 1);
  }, []);

  useEffect(() => {
    let active = true;
    const params = new URLSearchParams();
    if (searchQuery.trim().length > 0) params.set("q", searchQuery.trim());
    if (typeFilter !== "all") params.set("type", typeFilter);
    if (categoryFilter !== "all") params.set("category_slug", categoryFilter);
    if (currencyFilter !== "all") params.set("currency", currencyFilter);
    const query = params.toString();

    apiFetch<TransactionRecord[]>(query ? `/api/v1/transactions?${query}` : "/api/v1/transactions")
      .then((data) => {
        if (!active) return;
        setTransactions(Array.isArray(data) ? data : []);
        setErrorMsg(null);
      })
      .catch((error: unknown) => {
        if (!active) return;
        setErrorMsg(
          error instanceof ApiClientError
            ? error.message
            : "İşlem listesi yüklenemedi. Lütfen tekrar deneyin.",
        );
        setTransactions([]);
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [searchQuery, typeFilter, categoryFilter, currencyFilter, refreshTick]);

  const openCreateForm = () => {
    setEditingTx(null);
    reset({
      type: "expense",
      description: "",
      amountText: "",
      currency: defaultCurrency,
      occurredAt: todayIso(),
      categorySlug: "market-gida",
      isApproximate: false,
    });
    setFormOpen(true);
  };

  const openEditForm = (tx: TransactionRecord) => {
    setEditingTx(tx);
    reset({
      type: tx.type,
      description: tx.description,
      amountText: formatMinorToTurkishInput(tx.amount_minor),
      currency: tx.currency,
      occurredAt: tx.occurred_at.slice(0, 10),
      categorySlug: tx.category_slug ?? "diger",
      isApproximate: tx.is_approximate,
    });
    setFormOpen(true);
  };

  const onSaveTransaction = handleSubmit(async (values) => {
    const amountMinor = parseTurkishAmountToMinor(values.amountText);
    if (amountMinor === null || amountMinor <= 0) {
      setErrorMsg("Geçerli bir pozitif Türkçe tutar girin.");
      return;
    }

    setIsSavingTx(true);
    setErrorMsg(null);
    setSuccessMsg(null);

    const payload = {
      type: values.type,
      description: values.description,
      amount_minor: amountMinor,
      currency: values.currency,
      occurred_at: values.occurredAt,
      category_slug: values.categorySlug,
      is_approximate: values.isApproximate,
      source: editingTx ? editingTx.source : "manual",
    };

    try {
      if (editingTx) {
        await apiFetch<TransactionRecord>(`/api/v1/transactions/${editingTx.id}`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
        setSuccessMsg("İşlem kaydı güncellendi.");
      } else {
        await apiFetch<TransactionRecord>("/api/v1/transactions", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        setSuccessMsg("Yeni işlem başarıyla eklendi.");
      }
      setFormOpen(false);
      setEditingTx(null);
      loadTransactions();
    } catch (error) {
      setErrorMsg(
        error instanceof ApiClientError ? error.message : "İşlem kaydedilemedi.",
      );
    } finally {
      setIsSavingTx(false);
    }
  });

  const handleConfirmDelete = async () => {
    if (!txToDelete) {
      return;
    }
    setIsDeletingTx(true);
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      await apiFetch<void>(`/api/v1/transactions/${txToDelete.id}`, {
        method: "DELETE",
      });
      setSuccessMsg(`"${txToDelete.description}" işlemi silindi.`);
      setTxToDelete(null);
      loadTransactions();
    } catch (error) {
      setErrorMsg(
        error instanceof ApiClientError ? error.message : "İşlem silinemedi.",
      );
    } finally {
      setIsDeletingTx(false);
    }
  };

  const handleCsvTextChange = (value: string) => {
    setCsvContent(value);
    setCsvPreview(null);
    const headers = detectCsvHeaders(value);
    setDetectedHeaders(headers);
    if (headers.length > 0) {
      const findMatch = (candidates: string[]) =>
        headers.find((h) => candidates.some((c) => h.toLowerCase().includes(c)));
      const d = findMatch(["tarih", "date"]);
      const desc = findMatch(["aciklama", "açıklama", "desc", "isim"]);
      const amt = findMatch(["tutar", "miktar", "amount"]);
      const tp = findMatch(["tur", "tür", "type"]);
      const cat = findMatch(["kategori", "category"]);
      if (d) setDateCol(d);
      if (desc) setDescriptionCol(desc);
      if (amt) setAmountCol(amt);
      if (tp) setTypeCol(tp);
      if (cat) setCategoryCol(cat);
    }
  };

  const handleCsvFileUpload = async (file: File | undefined) => {
    if (!file) {
      return;
    }
    if (file.size > 2 * 1024 * 1024) {
      setErrorMsg("CSV dosyası en fazla 2 MB olabilir.");
      return;
    }
    setCsvFilename(file.name);
    const text = await file.text();
    handleCsvTextChange(text);
  };

  const handlePreviewCsv = async () => {
    if (csvContent.trim().length === 0) {
      setErrorMsg("Lütfen bir CSV dosyası seçin veya CSV içeriğini yapıştırın.");
      return;
    }
    setIsPreviewingCsv(true);
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const preview = await apiFetch<CsvPreviewResponseDTO>("/api/v1/imports/preview", {
        method: "POST",
        body: JSON.stringify({
          filename: csvFilename.trim() || "islemler.csv",
          content: csvContent,
          default_currency: csvCurrency,
          mapping: {
            date_col: dateCol.trim() || null,
            description_col: descriptionCol.trim() || null,
            amount_col: amountCol.trim() || null,
            type_col: typeCol.trim() || null,
            category_col: categoryCol.trim() || null,
          },
        }),
      });
      setCsvPreview(preview);
      setSuccessMsg(
        `Önizleme hazır: ${preview.valid_rows} geçerli, ${preview.duplicate_rows} mükerrer, ${preview.invalid_rows} hatalı satır bulundu.`,
      );
    } catch (error) {
      setErrorMsg(
        error instanceof ApiClientError ? error.message : "CSV önizlemesi oluşturulamadı.",
      );
      setCsvPreview(null);
    } finally {
      setIsPreviewingCsv(false);
    }
  };

  const handleConfirmImport = async () => {
    if (!csvPreview) {
      return;
    }
    setIsConfirmingImport(true);
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const result = await apiFetch<{ imported_rows?: number }>("/api/v1/imports/confirm", {
        method: "POST",
        body: JSON.stringify({ import_id: csvPreview.import_id }),
      });
      const count = result?.imported_rows ?? csvPreview.valid_rows;
      setConfirmImportOpen(false);
      setCsvPreview(null);
      setCsvContent("");
      setSuccessMsg(`${count} geçerli işlem hesabınıza başarıyla aktarıldı.`);
      setActiveTab("list");
      loadTransactions();
    } catch (error) {
      setErrorMsg(
        error instanceof ApiClientError ? error.message : "CSV içe aktarma onaylanamadı.",
      );
    } finally {
      setIsConfirmingImport(false);
    }
  };

  const typeBadgeVariant = (type: TransactionType): "success" | "muted" | "warning" | "accent" => {
    switch (type) {
      case "income":
        return "success";
      case "debt_payment":
        return "warning";
      case "saving":
        return "accent";
      default:
        return "muted";
    }
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6 lg:px-8">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-1">
          <h1 className="text-2xl font-bold tracking-tight text-foreground sm:text-3xl">
            İşlemler
          </h1>
          <p className="text-sm text-muted-foreground">
            Manuel gelir/gider kayıtlarınızı yönetin veya önizleme onaylı CSV içe aktarımı yapın.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            variant={activeTab === "list" ? "default" : "outline"}
            size="sm"
            onClick={() => setActiveTab("list")}
            aria-pressed={activeTab === "list"}
          >
            <ReceiptText className="h-4 w-4" aria-hidden="true" />
            İşlemlerim
          </Button>
          <Button
            type="button"
            variant={activeTab === "csv" ? "default" : "outline"}
            size="sm"
            onClick={() => setActiveTab("csv")}
            aria-pressed={activeTab === "csv"}
          >
            <FileSpreadsheet className="h-4 w-4" aria-hidden="true" />
            CSV İçe Aktarma
          </Button>
        </div>
      </div>

      {errorMsg ? <AuthAlert variant="error" message={errorMsg} /> : null}
      {successMsg ? <AuthAlert variant="success" message={successMsg} /> : null}

      {activeTab === "list" ? (
        <div className="space-y-5">
          {/* Toolbar */}
          <Card>
            <CardContent className="space-y-4 p-4">
              <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
                <div className="relative flex-1">
                  <Search
                    className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground"
                    aria-hidden="true"
                  />
                  <Input
                    type="search"
                    placeholder="Açıklamada ara..."
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    aria-label="İşlem açıklamasında ara"
                    className="pl-9"
                  />
                </div>

                <div className="flex flex-wrap gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={loadTransactions}
                    disabled={loading}
                  >
                    <RefreshCw
                      className={cn("h-4 w-4", loading && "animate-spin")}
                      aria-hidden="true"
                    />
                    Yenile
                  </Button>
                  <Button type="button" variant="accent" size="sm" onClick={openCreateForm}>
                    <Plus className="h-4 w-4" aria-hidden="true" />
                    Yeni İşlem Ekle
                  </Button>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <select
                  aria-label="İşlem türü filtresi"
                  value={typeFilter}
                  onChange={(e) => setTypeFilter(e.target.value)}
                  className="h-9 rounded-md border border-input bg-card px-2.5 text-xs text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  <option value="all">Tüm Türler</option>
                  <option value="income">Gelir</option>
                  <option value="expense">Gider</option>
                  <option value="debt_payment">Borç Ödemesi</option>
                  <option value="saving">Tasarruf</option>
                </select>

                <select
                  aria-label="Kategori filtresi"
                  value={categoryFilter}
                  onChange={(e) => setCategoryFilter(e.target.value)}
                  className="h-9 rounded-md border border-input bg-card px-2.5 text-xs text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  <option value="all">Tüm Kategoriler</option>
                  {CATEGORY_OPTIONS_TR.map((cat) => (
                    <option key={cat.slug} value={cat.slug}>
                      {cat.label}
                    </option>
                  ))}
                </select>

                <select
                  aria-label="Para birimi filtresi"
                  value={currencyFilter}
                  onChange={(e) => setCurrencyFilter(e.target.value)}
                  className="h-9 rounded-md border border-input bg-card px-2.5 text-xs text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  <option value="all">Tüm Para Birimleri</option>
                  {CURRENCY_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>
            </CardContent>
          </Card>

          {/* Create / Edit Form */}
          {formOpen ? (
            <Card className="border-accent/40 shadow-sm">
              <CardHeader className="flex-row items-center justify-between space-y-0 pb-4">
                <div>
                  <h2 className="text-base font-semibold text-foreground">
                    {editingTx ? "İşlemi Düzenle" : "Yeni Manuel İşlem"}
                  </h2>
                  <CardDescription>
                    Tutarları Türkçe biçimde girin (örn. 1.250,50); sistem kayıpsız kuruşa çevirir.
                  </CardDescription>
                </div>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  aria-label="Formu kapat"
                  onClick={() => {
                    setFormOpen(false);
                    setEditingTx(null);
                  }}
                >
                  <X className="h-4 w-4" aria-hidden="true" />
                </Button>
              </CardHeader>
              <CardContent>
                <form
                  onSubmit={(event) => {
                    void onSaveTransaction(event);
                  }}
                  noValidate
                  className="space-y-4"
                >
                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                    <div className="space-y-1.5">
                      <Label htmlFor="tx-type">İşlem Türü</Label>
                      <select
                        id="tx-type"
                        className="flex h-10 w-full rounded-md border border-input bg-card px-3 py-2 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                        {...register("type")}
                      >
                        <option value="expense">Gider</option>
                        <option value="income">Gelir</option>
                        <option value="debt_payment">Borç Ödemesi</option>
                        <option value="saving">Tasarruf</option>
                      </select>
                    </div>

                    <div className="space-y-1.5 sm:col-span-2">
                      <Label htmlFor="tx-desc">Açıklama</Label>
                      <Input
                        id="tx-desc"
                        placeholder="Örn. Haftalık market alışverişi"
                        aria-invalid={Boolean(errors.description)}
                        {...register("description")}
                      />
                      {errors.description ? (
                        <p role="alert" className="text-xs font-medium text-destructive">
                          {errors.description.message}
                        </p>
                      ) : null}
                    </div>

                    <div className="space-y-1.5">
                      <Label htmlFor="tx-amount">Tutar (örn. 1.250,50)</Label>
                      <Input
                        id="tx-amount"
                        inputMode="decimal"
                        placeholder="1.250,50"
                        aria-invalid={Boolean(errors.amountText)}
                        {...register("amountText")}
                      />
                      {errors.amountText ? (
                        <p role="alert" className="text-xs font-medium text-destructive">
                          {errors.amountText.message}
                        </p>
                      ) : parsedAmountPreview !== null ? (
                        <p className="text-xs text-success tabular-nums">
                          Kaydedilecek tutar:{" "}
                          <strong>{formatMinorCurrency(parsedAmountPreview, watchedCurrency)}</strong>
                        </p>
                      ) : null}
                    </div>

                    <div className="space-y-1.5">
                      <Label htmlFor="tx-currency">Para Birimi</Label>
                      <select
                        id="tx-currency"
                        className="flex h-10 w-full rounded-md border border-input bg-card px-3 py-2 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                        {...register("currency")}
                      >
                        {CURRENCY_OPTIONS.map((opt) => (
                          <option key={opt.value} value={opt.value}>
                            {opt.label}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div className="space-y-1.5">
                      <Label htmlFor="tx-date">Tarih</Label>
                      <Input
                        id="tx-date"
                        type="date"
                        aria-invalid={Boolean(errors.occurredAt)}
                        {...register("occurredAt")}
                      />
                    </div>

                    <div className="space-y-1.5 sm:col-span-2">
                      <Label htmlFor="tx-category">Kategori</Label>
                      <select
                        id="tx-category"
                        className="flex h-10 w-full rounded-md border border-input bg-card px-3 py-2 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                        {...register("categorySlug")}
                      >
                        {CATEGORY_OPTIONS_TR.map((cat) => (
                          <option key={cat.slug} value={cat.slug}>
                            {cat.label}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div className="flex items-end pb-2">
                      <label className="flex cursor-pointer items-center gap-2 text-sm text-foreground">
                        <input
                          type="checkbox"
                          className="h-4 w-4 rounded border-border accent-accent"
                          {...register("isApproximate")}
                        />
                        Yaklaşık tutar olarak işaretle
                      </label>
                    </div>
                  </div>

                  <div className="flex justify-end gap-2 border-t border-border pt-4">
                    <Button
                      type="button"
                      variant="outline"
                      onClick={() => {
                        setFormOpen(false);
                        setEditingTx(null);
                      }}
                    >
                      Vazgeç
                    </Button>
                    <Button type="submit" variant="accent" disabled={isSavingTx}>
                      {isSavingTx ? (
                        <>
                          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                          Kaydediliyor...
                        </>
                      ) : editingTx ? (
                        "Güncelle"
                      ) : (
                        "İşlemi Kaydet"
                      )}
                    </Button>
                  </div>
                </form>
              </CardContent>
            </Card>
          ) : null}

          {/* Transaction List */}
          {loading ? (
            <Card className="animate-pulse">
              <CardContent className="space-y-3 p-6">
                {Array.from({ length: 5 }).map((_, i) => (
                  <div key={i} className="h-10 w-full rounded bg-muted" />
                ))}
              </CardContent>
            </Card>
          ) : transactions.length === 0 ? (
            <EmptyState
              icon={ReceiptText}
              title="Henüz işlem kaydı bulunmuyor"
              description="Filtrelere uygun işlem yok. Yeni bir manuel işlem ekleyebilir veya CSV İçe Aktarma sekmesini kullanabilirsiniz."
              action={
                <>
                  <Button type="button" variant="accent" onClick={openCreateForm}>
                    <Plus className="h-4 w-4" aria-hidden="true" />
                    Yeni İşlem Ekle
                  </Button>
                  <Button type="button" variant="outline" onClick={() => setActiveTab("csv")}>
                    <FileSpreadsheet className="h-4 w-4" aria-hidden="true" />
                    CSV İçe Aktar
                  </Button>
                </>
              }
            />
          ) : (
            <Card>
              <CardContent className="p-0">
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[720px] text-left text-sm">
                    <thead>
                      <tr className="border-b border-border bg-muted/40 text-xs font-semibold text-muted-foreground">
                        <th className="px-4 py-3">Tarih</th>
                        <th className="px-4 py-3">Açıklama</th>
                        <th className="px-4 py-3">Kategori</th>
                        <th className="px-4 py-3">Tür</th>
                        <th className="px-4 py-3 text-right">Tutar</th>
                        <th className="px-4 py-3 text-right">İşlemler</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {transactions.map((tx) => (
                        <tr key={tx.id} className="hover:bg-muted/20">
                          <td className="whitespace-nowrap px-4 py-3 text-xs text-muted-foreground tabular-nums">
                            {formatDateTr(tx.occurred_at)}
                          </td>
                          <td className="px-4 py-3">
                            <p className="font-medium text-foreground">{tx.description}</p>
                            <div className="mt-0.5 flex flex-wrap gap-1.5">
                              <span className="text-[11px] text-muted-foreground">
                                {TX_SOURCE_LABELS_TR[tx.source]}
                              </span>
                              {tx.is_approximate ? (
                                <span className="text-[11px] text-warning">· Yaklaşık</span>
                              ) : null}
                            </div>
                          </td>
                          <td className="px-4 py-3 text-xs text-foreground">
                            {getCategoryLabelTr(tx.category_slug)}
                          </td>
                          <td className="px-4 py-3">
                            <Badge variant={typeBadgeVariant(tx.type)}>
                              {TX_TYPE_LABELS_TR[tx.type]}
                            </Badge>
                          </td>
                          <td
                            className={cn(
                              "whitespace-nowrap px-4 py-3 text-right font-semibold tabular-nums",
                              tx.type === "income"
                                ? "text-success"
                                : tx.type === "saving"
                                  ? "text-teal-700"
                                  : "text-foreground",
                            )}
                          >
                            {tx.type === "income" ? "+" : "-"}
                            {formatMinorCurrency(tx.amount_minor, tx.currency)}
                          </td>
                          <td className="whitespace-nowrap px-4 py-3 text-right">
                            <div className="inline-flex items-center gap-1">
                              <Button
                                type="button"
                                variant="ghost"
                                size="icon"
                                className="h-8 w-8"
                                aria-label={`${tx.description} işlemini düzenle`}
                                onClick={() => openEditForm(tx)}
                              >
                                <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                              </Button>
                              <Button
                                type="button"
                                variant="ghost"
                                size="icon"
                                className="h-8 w-8 text-destructive hover:bg-red-50 hover:text-destructive"
                                aria-label={`${tx.description} işlemini sil`}
                                onClick={() => setTxToDelete(tx)}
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
        </div>
      ) : (
        /* CSV Import Tab */
        <div className="space-y-5">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">CSV İçe Aktarma (Önizleme ve Onay Zorunlu)</CardTitle>
              <CardDescription>
                Yalnızca sentetik test CSV dosyaları yükleyin. Gerçek banka ekstresi, IBAN veya kart
                numarası içermediğinden emin olun.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-5">
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <div className="space-y-1.5">
                  <Label htmlFor="csv-file">CSV Dosyası Seç (.csv)</Label>
                  <Input
                    id="csv-file"
                    type="file"
                    accept=".csv,text/csv"
                    onChange={(e) => {
                      void handleCsvFileUpload(e.target.files?.[0]);
                    }}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="csv-filename">Dosya Adı</Label>
                  <Input
                    id="csv-filename"
                    value={csvFilename}
                    onChange={(e) => setCsvFilename(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="csv-currency">Varsayılan Para Birimi</Label>
                  <select
                    id="csv-currency"
                    value={csvCurrency}
                    onChange={(e) => setCsvCurrency(e.target.value as CurrencyCode)}
                    className="flex h-10 w-full rounded-md border border-input bg-card px-3 py-2 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    {CURRENCY_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="csv-paste">Veya CSV İçeriğini Yapıştırın</Label>
                <Textarea
                  id="csv-paste"
                  rows={5}
                  placeholder={`tarih,aciklama,tutar,tur,kategori\n2026-12-01,Sentetik Market,1250.50,expense,market-gida`}
                  value={csvContent}
                  onChange={(e) => handleCsvTextChange(e.target.value)}
                  className="font-mono text-xs"
                />
                {detectedHeaders.length > 0 ? (
                  <p className="text-xs text-muted-foreground">
                    Algılanan sütunlar: <span className="font-mono">{detectedHeaders.join(", ")}</span>
                  </p>
                ) : null}
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
                <div className="space-y-1">
                  <Label htmlFor="map-date">Tarih Sütunu (date_col)</Label>
                  <Input id="map-date" value={dateCol} onChange={(e) => setDateCol(e.target.value)} />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="map-desc">Açıklama (description_col)</Label>
                  <Input
                    id="map-desc"
                    value={descriptionCol}
                    onChange={(e) => setDescriptionCol(e.target.value)}
                  />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="map-amount">Tutar (amount_col)</Label>
                  <Input
                    id="map-amount"
                    value={amountCol}
                    onChange={(e) => setAmountCol(e.target.value)}
                  />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="map-type">Tür (type_col)</Label>
                  <Input id="map-type" value={typeCol} onChange={(e) => setTypeCol(e.target.value)} />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="map-cat">Kategori (category_col)</Label>
                  <Input
                    id="map-cat"
                    value={categoryCol}
                    onChange={(e) => setCategoryCol(e.target.value)}
                  />
                </div>
              </div>

              <div className="flex justify-end">
                <Button
                  type="button"
                  variant="accent"
                  disabled={isPreviewingCsv || csvContent.trim().length === 0}
                  onClick={() => void handlePreviewCsv()}
                >
                  {isPreviewingCsv ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      Önizleniyor...
                    </>
                  ) : (
                    <>
                      <Upload className="h-4 w-4" aria-hidden="true" />
                      Önizleme Oluştur
                    </>
                  )}
                </Button>
              </div>
            </CardContent>
          </Card>

          {csvPreview ? (
            <Card>
              <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <h2 className="text-base font-semibold text-foreground">
                    CSV Önizleme: {csvPreview.filename}
                  </h2>
                  <div className="mt-2 flex flex-wrap gap-2">
                    <Badge variant="outline">Toplam: {csvPreview.total_rows}</Badge>
                    <Badge variant="success">Geçerli: {csvPreview.valid_rows}</Badge>
                    <Badge variant="warning">Mükerrer: {csvPreview.duplicate_rows}</Badge>
                    <Badge variant="destructive">Hatalı: {csvPreview.invalid_rows}</Badge>
                  </div>
                </div>
                <Button
                  type="button"
                  variant="accent"
                  disabled={csvPreview.valid_rows === 0 || isConfirmingImport}
                  onClick={() => setConfirmImportOpen(true)}
                >
                  <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                  Onayla ve Kaydet ({csvPreview.valid_rows})
                </Button>
              </CardHeader>
              <CardContent className="p-0">
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[700px] text-left text-sm">
                    <thead>
                      <tr className="border-b border-border bg-muted/40 text-xs text-muted-foreground">
                        <th className="px-4 py-2.5">#</th>
                        <th className="px-4 py-2.5">Tarih</th>
                        <th className="px-4 py-2.5">Açıklama</th>
                        <th className="px-4 py-2.5">Tür / Kategori</th>
                        <th className="px-4 py-2.5 text-right">Tutar</th>
                        <th className="px-4 py-2.5">Durum</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {csvPreview.rows.map((row) => (
                        <tr key={row.row_number}>
                          <td className="px-4 py-2.5 text-xs text-muted-foreground tabular-nums">
                            {row.row_number}
                          </td>
                          <td className="px-4 py-2.5 text-xs tabular-nums">
                            {row.occurred_at ? formatDateTr(row.occurred_at) : "—"}
                          </td>
                          <td className="px-4 py-2.5">
                            <p className="font-medium text-foreground">{row.description}</p>
                            {row.error_message ? (
                              <p className="text-xs text-destructive">{row.error_message}</p>
                            ) : null}
                          </td>
                          <td className="px-4 py-2.5 text-xs">
                            {TX_TYPE_LABELS_TR[row.type]} · {getCategoryLabelTr(row.category_slug)}
                          </td>
                          <td className="px-4 py-2.5 text-right font-semibold tabular-nums">
                            {row.amount_minor !== null
                              ? formatMinorCurrency(row.amount_minor, row.currency)
                              : "—"}
                          </td>
                          <td className="px-4 py-2.5">
                            {row.is_duplicate ? (
                              <Badge variant="warning">Mükerrer</Badge>
                            ) : row.is_valid ? (
                              <Badge variant="success">Geçerli</Badge>
                            ) : (
                              <Badge variant="destructive">Hatalı</Badge>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>
          ) : null}
        </div>
      )}

      <DisclaimerBanner />

      <DialogConfirm
        open={txToDelete !== null}
        title="İşlemi Silmeyi Onayla"
        description={
          txToDelete
            ? `"${txToDelete.description}" (${formatMinorCurrency(txToDelete.amount_minor, txToDelete.currency)}) kaydını kalıcı olarak silmek istediğinize emin misiniz?`
            : ""
        }
        confirmLabel="Evet, Sil"
        variant="destructive"
        isPending={isDeletingTx}
        onConfirm={() => void handleConfirmDelete()}
        onCancel={() => setTxToDelete(null)}
      />

      <DialogConfirm
        open={confirmImportOpen}
        title="CSV İçe Aktarmayı Onayla"
        description={
          csvPreview
            ? `"${csvPreview.filename}" dosyasındaki ${csvPreview.valid_rows} geçerli işlem hesabınıza aktarılacaktır. Mükerrer (${csvPreview.duplicate_rows}) ve hatalı (${csvPreview.invalid_rows}) satırlar atlanacaktır.`
            : ""
        }
        confirmLabel="Onayla ve Kaydet"
        variant="accent"
        isPending={isConfirmingImport}
        onConfirm={() => void handleConfirmImport()}
        onCancel={() => setConfirmImportOpen(false)}
      />
    </div>
  );
}
