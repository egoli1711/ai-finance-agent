"use client";

import { startTransition, useActionState } from "react";
import Link from "next/link";
import { zodResolver } from "@hookform/resolvers/zod";
import { Loader2, Mail } from "lucide-react";
import { useForm } from "react-hook-form";
import { resetPasswordRequestAction } from "@/app/(auth)/actions";
import { AuthAlert } from "@/components/auth/auth-alert";
import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  INITIAL_AUTH_ACTION_STATE,
  type ResetPasswordRequestInput,
  resetPasswordRequestSchema,
} from "@/lib/auth/schemas";
import { cn } from "@/lib/utils";

export function ResetPasswordForm() {
  const [state, formAction, isPending] = useActionState(
    resetPasswordRequestAction,
    INITIAL_AUTH_ACTION_STATE,
  );

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<ResetPasswordRequestInput>({
    resolver: zodResolver(resetPasswordRequestSchema),
    defaultValues: {
      email: "",
    },
  });

  const emailError = errors.email?.message ?? state.fieldErrors?.email?.[0];

  const onSubmit = handleSubmit((values) => {
    const formData = new FormData();
    formData.set("email", values.email);

    startTransition(() => {
      formAction(formData);
    });
  });

  if (state.status === "success" && state.message) {
    return (
      <div className="space-y-4">
        <AuthAlert variant="success" message={state.message} />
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
        <Label htmlFor="reset-email">Kayıtlı E-posta Adresi</Label>
        <Input
          id="reset-email"
          type="email"
          autoComplete="email"
          inputMode="email"
          placeholder="ornek@sentetik.test"
          disabled={isPending}
          aria-invalid={Boolean(emailError)}
          aria-describedby={emailError ? "reset-email-error" : undefined}
          {...register("email")}
        />
        {emailError ? (
          <p id="reset-email-error" role="alert" className="text-xs font-medium text-destructive">
            {emailError}
          </p>
        ) : null}
      </div>

      <Button type="submit" variant="accent" size="lg" className="w-full" disabled={isPending}>
        {isPending ? (
          <>
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            Gönderiliyor...
          </>
        ) : (
          <>
            <Mail className="h-4 w-4" aria-hidden="true" />
            Sıfırlama Bağlantısı Gönder
          </>
        )}
      </Button>
    </form>
  );
}
