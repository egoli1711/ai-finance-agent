"use client";

import { startTransition, useActionState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { Loader2, Save } from "lucide-react";
import { useForm } from "react-hook-form";
import type { CurrencyCode } from "@ai-finance/shared-contracts";
import { updateProfileAction } from "@/app/(auth)/actions";
import { AuthAlert } from "@/components/auth/auth-alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  CURRENCY_OPTIONS,
  INITIAL_AUTH_ACTION_STATE,
  TIMEZONE_OPTIONS,
  type UpdateProfileInput,
  updateProfileSchema,
} from "@/lib/auth/schemas";

interface ProfileFormProps {
  initialDisplayName: string;
  initialCurrency: CurrencyCode;
  initialTimezone: string;
}

export function ProfileForm({
  initialDisplayName,
  initialCurrency,
  initialTimezone,
}: ProfileFormProps) {
  const [state, formAction, isPending] = useActionState(
    updateProfileAction,
    INITIAL_AUTH_ACTION_STATE,
  );

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<UpdateProfileInput>({
    resolver: zodResolver(updateProfileSchema),
    defaultValues: {
      displayName: initialDisplayName,
      defaultCurrency: initialCurrency,
      timezone: initialTimezone,
    },
  });

  const displayNameError = errors.displayName?.message ?? state.fieldErrors?.displayName?.[0];
  const currencyError = errors.defaultCurrency?.message ?? state.fieldErrors?.defaultCurrency?.[0];
  const timezoneError = errors.timezone?.message ?? state.fieldErrors?.timezone?.[0];

  const timezoneOptions = TIMEZONE_OPTIONS.some((opt) => opt.value === initialTimezone)
    ? TIMEZONE_OPTIONS
    : [{ value: initialTimezone, label: initialTimezone }, ...TIMEZONE_OPTIONS];

  const onSubmit = handleSubmit((values) => {
    const formData = new FormData();
    formData.set("displayName", values.displayName);
    formData.set("defaultCurrency", values.defaultCurrency);
    formData.set("timezone", values.timezone);

    startTransition(() => {
      formAction(formData);
    });
  });

  return (
    <form
      action={formAction}
      onSubmit={(event) => {
        void onSubmit(event);
      }}
      noValidate
      className="space-y-5"
    >
      {state.status === "error" && state.message ? (
        <AuthAlert variant="error" message={state.message} />
      ) : null}

      {state.status === "success" && state.message ? (
        <AuthAlert variant="success" message={state.message} />
      ) : null}

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <div className="space-y-1.5 md:col-span-2">
          <Label htmlFor="profile-display-name">Görünen Ad</Label>
          <Input
            id="profile-display-name"
            type="text"
            autoComplete="name"
            placeholder="Örn. Deniz Yılmaz"
            disabled={isPending}
            aria-invalid={Boolean(displayNameError)}
            aria-describedby={
              displayNameError
                ? "profile-display-name-error profile-display-name-hint"
                : "profile-display-name-hint"
            }
            {...register("displayName")}
          />
          <p id="profile-display-name-hint" className="text-xs text-muted-foreground">
            Yalnızca arayüzde hitap amacıyla kullanılır; yetkilendirme kararlarında kullanılmaz.
          </p>
          {displayNameError ? (
            <p
              id="profile-display-name-error"
              role="alert"
              className="text-xs font-medium text-destructive"
            >
              {displayNameError}
            </p>
          ) : null}
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="profile-currency">Varsayılan Para Birimi</Label>
          <select
            id="profile-currency"
            disabled={isPending}
            aria-invalid={Boolean(currencyError)}
            aria-describedby={currencyError ? "profile-currency-error" : undefined}
            className="flex h-10 w-full rounded-md border border-input bg-card px-3 py-2 text-sm text-foreground shadow-xs transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1 focus-visible:ring-offset-background disabled:cursor-not-allowed disabled:opacity-50 aria-invalid:border-destructive"
            {...register("defaultCurrency")}
          >
            {CURRENCY_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
          {currencyError ? (
            <p
              id="profile-currency-error"
              role="alert"
              className="text-xs font-medium text-destructive"
            >
              {currencyError}
            </p>
          ) : null}
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="profile-timezone">Saat Dilimi</Label>
          <select
            id="profile-timezone"
            disabled={isPending}
            aria-invalid={Boolean(timezoneError)}
            aria-describedby={timezoneError ? "profile-timezone-error" : undefined}
            className="flex h-10 w-full rounded-md border border-input bg-card px-3 py-2 text-sm text-foreground shadow-xs transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1 focus-visible:ring-offset-background disabled:cursor-not-allowed disabled:opacity-50 aria-invalid:border-destructive"
            {...register("timezone")}
          >
            {timezoneOptions.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
          {timezoneError ? (
            <p
              id="profile-timezone-error"
              role="alert"
              className="text-xs font-medium text-destructive"
            >
              {timezoneError}
            </p>
          ) : null}
        </div>
      </div>

      <div className="flex flex-col items-stretch justify-between gap-3 border-t border-border pt-4 sm:flex-row sm:items-center">
        <p className="text-xs text-muted-foreground">
          Değişiklikler yalnızca kendi profil kaydınızda (RLS korumalı) güncellenir.
        </p>
        <Button type="submit" variant="accent" disabled={isPending}>
          {isPending ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              Kaydediliyor...
            </>
          ) : (
            <>
              <Save className="h-4 w-4" aria-hidden="true" />
              Değişiklikleri Kaydet
            </>
          )}
        </Button>
      </div>
    </form>
  );
}
