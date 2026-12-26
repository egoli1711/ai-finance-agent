"use client";

import { startTransition, useActionState, useState } from "react";
import { Download, Loader2, ShieldAlert, ShieldCheck, Trash2 } from "lucide-react";
import type { CurrencyCode } from "@ai-finance/shared-contracts";
import {
  type ConsentActionState,
  updateAiConsentAction,
} from "@/app/(dashboard)/ayarlar/actions";
import { AuthAlert } from "@/components/auth/auth-alert";
import { ProfileForm } from "@/components/dashboard/profile-form";
import { DisclaimerBanner } from "@/components/ui/ai-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader } from "@/components/ui/card";
import { DialogConfirm } from "@/components/ui/dialog-confirm";
import { apiDownloadBlob, apiFetch, ApiClientError, triggerBrowserDownload } from "@/lib/api/client";
import { formatDateTimeTr } from "@/lib/finance/format";
import { cn } from "@/lib/utils";

const INITIAL_CONSENT_STATE: ConsentActionState = { status: "idle" };

interface SettingsViewProps {
  userEmail: string;
  initialDisplayName: string;
  initialCurrency: CurrencyCode;
  initialTimezone: string;
  initialAiConsent: boolean;
  lastConsentAt: string | null;
  lastConsentVersion: string | null;
}

export function SettingsView({
  userEmail,
  initialDisplayName,
  initialCurrency,
  initialTimezone,
  initialAiConsent,
  lastConsentAt,
  lastConsentVersion,
}: SettingsViewProps) {
  const [consentState, consentAction, isSavingConsent] = useActionState(
    updateAiConsentAction,
    INITIAL_CONSENT_STATE,
  );
  const effectiveConsent =
    typeof consentState.accepted === "boolean" ? consentState.accepted : initialAiConsent;

  const [isExporting, setIsExporting] = useState(false);
  const [exportMsg, setExportMsg] = useState<{ variant: "success" | "error"; text: string } | null>(
    null,
  );

  const [deleteModalOpen, setDeleteModalOpen] = useState(false);
  const [isDeletingAccount, setIsDeletingAccount] = useState(false);
  const [deleteMsg, setDeleteMsg] = useState<{ variant: "success" | "error"; text: string } | null>(
    null,
  );

  const handleToggleConsent = () => {
    const formData = new FormData();
    formData.set("accepted", effectiveConsent ? "false" : "true");
    startTransition(() => {
      consentAction(formData);
    });
  };

  const handleExportJson = async () => {
    setIsExporting(true);
    setExportMsg(null);
    try {
      const { blob, filename } = await apiDownloadBlob("/api/v1/account/export");
      triggerBrowserDownload(blob, filename ?? "ai-finance-verilerim.json");
      setExportMsg({
        variant: "success",
        text: "Hesap verileriniz JSON biçiminde indirildi.",
      });
    } catch (error) {
      setExportMsg({
        variant: "error",
        text:
          error instanceof ApiClientError
            ? error.message
            : "Veri dışa aktarma işlemi tamamlanamadı.",
      });
    } finally {
      setIsExporting(false);
    }
  };

  const handleConfirmDeleteAccount = async () => {
    setIsDeletingAccount(true);
    setDeleteMsg(null);
    try {
      const res = await apiFetch<{ message_tr?: string; message?: string }>(
        "/api/v1/account/delete-request",
        {
          method: "POST",
          body: JSON.stringify({ confirmation: true }),
        },
      );
      setDeleteModalOpen(false);
      setDeleteMsg({
        variant: "success",
        text:
          res?.message_tr ??
          res?.message ??
          "Hesap silme talebiniz kaydedildi. Talebiniz doğrulama sonrası işleme alınacaktır.",
      });
    } catch (error) {
      setDeleteModalOpen(false);
      setDeleteMsg({
        variant: "error",
        text:
          error instanceof ApiClientError
            ? error.message
            : "Hesap silme talebi şu anda gönderilemedi.",
      });
    } finally {
      setIsDeletingAccount(false);
    }
  };

  return (
    <div className="mx-auto max-w-4xl space-y-6 px-4 py-6 sm:px-6 lg:px-8">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight text-foreground sm:text-3xl">Ayarlar</h1>
        <p className="text-sm text-muted-foreground">
          Profil tercihlerinizi, KVKK / AI veri işleme onayınızı ve veri taşınabilirliği haklarınızı
          yönetin.
        </p>
      </div>

      {/* Profile Preferences (reuses ProfileForm) */}
      <Card>
        <CardHeader>
          <h2 className="text-lg font-semibold leading-snug tracking-tight">
            Profil ve Tercihler
          </h2>
          <CardDescription>
            Kayıtlı e-posta adresiniz: <strong className="text-foreground">{userEmail}</strong>
          </CardDescription>
        </CardHeader>
        <CardContent>
          <ProfileForm
            initialDisplayName={initialDisplayName}
            initialCurrency={initialCurrency}
            initialTimezone={initialTimezone}
          />
        </CardContent>
      </Card>

      {/* AI Data Processing Consent (KVKK) */}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-semibold leading-snug tracking-tight">
              AI Veri İşleme Onayı (KVKK)
            </h2>
            <Badge variant={effectiveConsent ? "success" : "warning"}>
              {effectiveConsent ? (
                <>
                  <ShieldCheck className="h-3 w-3" aria-hidden="true" />
                  Onaylandı
                </>
              ) : (
                <>
                  <ShieldAlert className="h-3 w-3" aria-hidden="true" />
                  Onay Bekliyor
                </>
              )}
            </Badge>
          </div>
          <CardDescription>
            Bu tercih append-only olarak <code className="rounded bg-muted px-1 py-0.5 text-xs">user_consents</code>{" "}
            tablosuna kaydedilir; geri çekme işlemi yeni bir satır olarak saklanır.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {consentState.status === "error" && consentState.message ? (
            <AuthAlert variant="error" message={consentState.message} />
          ) : null}
          {consentState.status === "success" && consentState.message ? (
            <AuthAlert variant="success" message={consentState.message} />
          ) : null}

          <div className="flex flex-col gap-4 rounded-xl border border-border bg-muted/30 p-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="space-y-1">
              <p className="text-sm font-medium text-foreground">
                Sentetik finans metinlerinin AI analizinde işlenmesine izin ver
              </p>
              <p className="text-xs leading-relaxed text-muted-foreground">
                Google AI Studio Free Tier kullanılırken gerçek IBAN, kart numarası veya kişisel
                belge yüklemeyeceğimi kabul ediyorum.
              </p>
              {lastConsentAt ? (
                <p className="text-[11px] text-muted-foreground">
                  Son kayıt: {formatDateTimeTr(lastConsentAt)}
                  {lastConsentVersion ? ` · Sürüm: ${lastConsentVersion}` : ""}
                </p>
              ) : null}
            </div>

            <button
              type="button"
              role="switch"
              aria-checked={effectiveConsent}
              aria-label="AI veri işleme onayını aç veya kapat"
              disabled={isSavingConsent}
              onClick={handleToggleConsent}
              className={cn(
                "relative inline-flex h-7 w-12 shrink-0 cursor-pointer items-center rounded-full border-2 border-transparent transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:opacity-50",
                effectiveConsent ? "bg-success" : "bg-slate-300",
              )}
            >
              <span
                className={cn(
                  "pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow-xs transition-transform",
                  effectiveConsent ? "translate-x-5" : "translate-x-0.5",
                )}
              />
            </button>
          </div>
        </CardContent>
      </Card>

      {/* Data Export (JSON) */}
      <Card>
        <CardHeader>
          <h2 className="text-lg font-semibold leading-snug tracking-tight">
            Veri Taşınabilirliği (JSON Dışa Aktarma)
          </h2>
          <CardDescription>
            İşlemlerinizi, bütçelerinizi, hedeflerinizi ve rapor kayıtlarınızı JSON dosyası olarak
            indirin.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {exportMsg ? (
            <AuthAlert variant={exportMsg.variant} message={exportMsg.text} />
          ) : null}

          <Button
            type="button"
            variant="outline"
            disabled={isExporting}
            onClick={() => void handleExportJson()}
          >
            {isExporting ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                Hazırlanıyor...
              </>
            ) : (
              <>
                <Download className="h-4 w-4" aria-hidden="true" />
                Verilerimi Dışa Aktar (JSON)
              </>
            )}
          </Button>
        </CardContent>
      </Card>

      {/* Account Deletion Request */}
      <Card className="border-destructive/30">
        <CardHeader>
          <h2 className="text-lg font-semibold leading-snug tracking-tight text-destructive">
            Hesap Silme Talebi
          </h2>
          <CardDescription>
            Bu işlem hesabınızın ve ilişkili tüm finansal verilerinizin kalıcı olarak silinmesi
            için resmi bir talep oluşturur.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {deleteMsg ? (
            <AuthAlert variant={deleteMsg.variant} message={deleteMsg.text} />
          ) : null}

          <Button
            type="button"
            variant="destructive"
            disabled={isDeletingAccount}
            onClick={() => setDeleteModalOpen(true)}
          >
            <Trash2 className="h-4 w-4" aria-hidden="true" />
            Hesap Silme Talebi Oluştur
          </Button>
        </CardContent>
      </Card>

      <DisclaimerBanner />

      <DialogConfirm
        open={deleteModalOpen}
        title="Hesap Silme Talebini Onayla"
        description={`"${userEmail}" hesabınız ve bu hesaba bağlı işlemler, bütçeler, hedefler ve raporlar için silme talebi göndermek istediğinize emin misiniz? Bu işlem geri alınamaz olabilir.`}
        confirmLabel="Talebi Gönder"
        variant="destructive"
        isPending={isDeletingAccount}
        onConfirm={() => void handleConfirmDeleteAccount()}
        onCancel={() => setDeleteModalOpen(false)}
      />
    </div>
  );
}
