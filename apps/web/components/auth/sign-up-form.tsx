"use client";

import { startTransition, useActionState, useState } from "react";
import Link from "next/link";
import { zodResolver } from "@hookform/resolvers/zod";
import { CheckCircle2, Eye, EyeOff, Loader2, UserPlus } from "lucide-react";
import { useForm } from "react-hook-form";
import { signUpAction } from "@/app/(auth)/actions";
import { AuthAlert } from "@/components/auth/auth-alert";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  INITIAL_AUTH_ACTION_STATE,
  type SignUpInput,
  signUpSchema,
} from "@/lib/auth/schemas";
import { cn } from "@/lib/utils";

export function SignUpForm() {
  const [state, formAction, isPending] = useActionState(signUpAction, INITIAL_AUTH_ACTION_STATE);
  const [showPassword, setShowPassword] = useState(false);

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<SignUpInput>({
    resolver: zodResolver(signUpSchema),
    defaultValues: {
      displayName: "",
      email: "",
      password: "",
      confirmPassword: "",
    },
  });

  const displayNameError = errors.displayName?.message ?? state.fieldErrors?.displayName?.[0];
  const emailError = errors.email?.message ?? state.fieldErrors?.email?.[0];
  const passwordError = errors.password?.message ?? state.fieldErrors?.password?.[0];
  const confirmPasswordError =
    errors.confirmPassword?.message ?? state.fieldErrors?.confirmPassword?.[0];

  const onSubmit = handleSubmit((values) => {
    const formData = new FormData();
    formData.set("displayName", values.displayName);
    formData.set("email", values.email);
    formData.set("password", values.password);
    formData.set("confirmPassword", values.confirmPassword);

    startTransition(() => {
      formAction(formData);
    });
  });

  if (state.status === "success") {
    return (
      <div className="space-y-4">
        <div
          role="status"
          aria-live="polite"
          className="rounded-lg border border-success/25 bg-success-surface p-4 text-success"
        >
          <div className="flex items-start gap-3">
            <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <div className="space-y-1">
              <p className="text-sm font-semibold">Doğrulama e-postası gönderildi</p>
              <p className="text-sm leading-relaxed">{state.message}</p>
            </div>
          </div>
        </div>

        <Link
          href="/giris"
          className={cn(buttonVariants({ variant: "default", size: "lg" }), "w-full")}
        >
          Giriş Sayfasına Dön
        </Link>
      </div>
    );
  }

  return (
    <form
      action={formAction}
      onSubmit={(event) => {
        void onSubmit(event);
      }}
      noValidate
      className="space-y-4"
    >
      {state.status === "error" && state.message ? (
        <AuthAlert variant="error" message={state.message} />
      ) : null}

      <div className="space-y-1.5">
        <Label htmlFor="signup-display-name">Ad Soyad</Label>
        <Input
          id="signup-display-name"
          type="text"
          autoComplete="name"
          placeholder="Örn. Deniz Yılmaz"
          disabled={isPending}
          aria-invalid={Boolean(displayNameError)}
          aria-describedby={displayNameError ? "signup-display-name-error" : undefined}
          {...register("displayName")}
        />
        {displayNameError ? (
          <p
            id="signup-display-name-error"
            role="alert"
            className="text-xs font-medium text-destructive"
          >
            {displayNameError}
          </p>
        ) : null}
      </div>

      <div className="space-y-1.5">
        <Label htmlFor="signup-email">E-posta Adresi</Label>
        <Input
          id="signup-email"
          type="email"
          autoComplete="email"
          inputMode="email"
          placeholder="ornek@sentetik.test"
          disabled={isPending}
          aria-invalid={Boolean(emailError)}
          aria-describedby={emailError ? "signup-email-error" : undefined}
          {...register("email")}
        />
        {emailError ? (
          <p id="signup-email-error" role="alert" className="text-xs font-medium text-destructive">
            {emailError}
          </p>
        ) : null}
      </div>

      <div className="space-y-1.5">
        <Label htmlFor="signup-password">Şifre</Label>
        <div className="relative">
          <Input
            id="signup-password"
            type={showPassword ? "text" : "password"}
            autoComplete="new-password"
            placeholder="En az 8 karakter"
            disabled={isPending}
            className="pr-10"
            aria-invalid={Boolean(passwordError)}
            aria-describedby={
              passwordError ? "signup-password-error signup-password-hint" : "signup-password-hint"
            }
            {...register("password")}
          />
          <button
            type="button"
            onClick={() => setShowPassword((prev) => !prev)}
            disabled={isPending}
            aria-label={showPassword ? "Şifreyi gizle" : "Şifreyi göster"}
            aria-pressed={showPassword}
            className="absolute inset-y-0 right-0 flex w-10 items-center justify-center rounded-r-md text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            {showPassword ? (
              <EyeOff className="h-4 w-4" aria-hidden="true" />
            ) : (
              <Eye className="h-4 w-4" aria-hidden="true" />
            )}
          </button>
        </div>
        <p id="signup-password-hint" className="text-xs text-muted-foreground">
          En az 8 karakter uzunluğunda benzersiz bir şifre belirleyin.
        </p>
        {passwordError ? (
          <p
            id="signup-password-error"
            role="alert"
            className="text-xs font-medium text-destructive"
          >
            {passwordError}
          </p>
        ) : null}
      </div>

      <div className="space-y-1.5">
        <Label htmlFor="signup-confirm-password">Şifre Tekrarı</Label>
        <Input
          id="signup-confirm-password"
          type={showPassword ? "text" : "password"}
          autoComplete="new-password"
          placeholder="Şifrenizi tekrar girin"
          disabled={isPending}
          aria-invalid={Boolean(confirmPasswordError)}
          aria-describedby={confirmPasswordError ? "signup-confirm-password-error" : undefined}
          {...register("confirmPassword")}
        />
        {confirmPasswordError ? (
          <p
            id="signup-confirm-password-error"
            role="alert"
            className="text-xs font-medium text-destructive"
          >
            {confirmPasswordError}
          </p>
        ) : null}
      </div>

      <Button type="submit" variant="accent" size="lg" className="w-full" disabled={isPending}>
        {isPending ? (
          <>
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            Hesap oluşturuluyor...
          </>
        ) : (
          <>
            <UserPlus className="h-4 w-4" aria-hidden="true" />
            Hesap Oluştur
          </>
        )}
      </Button>
    </form>
  );
}
