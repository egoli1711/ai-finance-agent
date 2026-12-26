"use client";

import { startTransition, useActionState, useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { Eye, EyeOff, KeyRound, Loader2 } from "lucide-react";
import { useForm } from "react-hook-form";
import { updatePasswordAction } from "@/app/(auth)/actions";
import { AuthAlert } from "@/components/auth/auth-alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  INITIAL_AUTH_ACTION_STATE,
  type UpdatePasswordInput,
  updatePasswordSchema,
} from "@/lib/auth/schemas";

export function UpdatePasswordForm() {
  const [state, formAction, isPending] = useActionState(
    updatePasswordAction,
    INITIAL_AUTH_ACTION_STATE,
  );
  const [showPassword, setShowPassword] = useState(false);

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<UpdatePasswordInput>({
    resolver: zodResolver(updatePasswordSchema),
    defaultValues: {
      password: "",
      confirmPassword: "",
    },
  });

  const passwordError = errors.password?.message ?? state.fieldErrors?.password?.[0];
  const confirmPasswordError =
    errors.confirmPassword?.message ?? state.fieldErrors?.confirmPassword?.[0];

  const onSubmit = handleSubmit((values) => {
    const formData = new FormData();
    formData.set("password", values.password);
    formData.set("confirmPassword", values.confirmPassword);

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
      className="space-y-4"
    >
      {state.status === "error" && state.message ? (
        <AuthAlert variant="error" message={state.message} />
      ) : null}

      <div className="space-y-1.5">
        <Label htmlFor="update-password">Yeni Şifre</Label>
        <div className="relative">
          <Input
            id="update-password"
            type={showPassword ? "text" : "password"}
            autoComplete="new-password"
            placeholder="En az 8 karakter"
            disabled={isPending}
            className="pr-10"
            aria-invalid={Boolean(passwordError)}
            aria-describedby={
              passwordError ? "update-password-error update-password-hint" : "update-password-hint"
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
        <p id="update-password-hint" className="text-xs text-muted-foreground">
          En az 8 karakter uzunluğunda yeni bir şifre belirleyin.
        </p>
        {passwordError ? (
          <p
            id="update-password-error"
            role="alert"
            className="text-xs font-medium text-destructive"
          >
            {passwordError}
          </p>
        ) : null}
      </div>

      <div className="space-y-1.5">
        <Label htmlFor="update-confirm-password">Yeni Şifre Tekrarı</Label>
        <Input
          id="update-confirm-password"
          type={showPassword ? "text" : "password"}
          autoComplete="new-password"
          placeholder="Yeni şifrenizi tekrar girin"
          disabled={isPending}
          aria-invalid={Boolean(confirmPasswordError)}
          aria-describedby={confirmPasswordError ? "update-confirm-password-error" : undefined}
          {...register("confirmPassword")}
        />
        {confirmPasswordError ? (
          <p
            id="update-confirm-password-error"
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
            Güncelleniyor...
          </>
        ) : (
          <>
            <KeyRound className="h-4 w-4" aria-hidden="true" />
            Şifreyi Güncelle
          </>
        )}
      </Button>
    </form>
  );
}
