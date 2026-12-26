"use client";

import { startTransition, useActionState, useState } from "react";
import Link from "next/link";
import { zodResolver } from "@hookform/resolvers/zod";
import { Eye, EyeOff, Loader2, LogIn } from "lucide-react";
import { useForm } from "react-hook-form";
import { signInAction } from "@/app/(auth)/actions";
import { AuthAlert } from "@/components/auth/auth-alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  INITIAL_AUTH_ACTION_STATE,
  type SignInInput,
  signInSchema,
} from "@/lib/auth/schemas";

interface SignInFormProps {
  nextPath: string;
}

export function SignInForm({ nextPath }: SignInFormProps) {
  const [state, formAction, isPending] = useActionState(signInAction, INITIAL_AUTH_ACTION_STATE);
  const [showPassword, setShowPassword] = useState(false);

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<SignInInput>({
    resolver: zodResolver(signInSchema),
    defaultValues: {
      email: "",
      password: "",
    },
  });

  const emailError = errors.email?.message ?? state.fieldErrors?.email?.[0];
  const passwordError = errors.password?.message ?? state.fieldErrors?.password?.[0];

  const onSubmit = handleSubmit((values) => {
    const formData = new FormData();
    formData.set("email", values.email);
    formData.set("password", values.password);
    formData.set("next", nextPath);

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
      <input type="hidden" name="next" value={nextPath} />

      {state.status === "error" && state.message ? (
        <AuthAlert variant="error" message={state.message} />
      ) : null}

      <div className="space-y-1.5">
        <Label htmlFor="signin-email">E-posta Adresi</Label>
        <Input
          id="signin-email"
          type="email"
          autoComplete="email"
          inputMode="email"
          placeholder="ornek@sentetik.test"
          disabled={isPending}
          aria-invalid={Boolean(emailError)}
          aria-describedby={emailError ? "signin-email-error" : undefined}
          {...register("email")}
        />
        {emailError ? (
          <p id="signin-email-error" role="alert" className="text-xs font-medium text-destructive">
            {emailError}
          </p>
        ) : null}
      </div>

      <div className="space-y-1.5">
        <div className="flex items-center justify-between gap-2">
          <Label htmlFor="signin-password">Şifre</Label>
          <Link
            href="/sifre-sifirla"
            className="text-xs font-medium text-accent underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
          >
            Şifremi unuttum
          </Link>
        </div>
        <div className="relative">
          <Input
            id="signin-password"
            type={showPassword ? "text" : "password"}
            autoComplete="current-password"
            placeholder="••••••••"
            disabled={isPending}
            className="pr-10"
            aria-invalid={Boolean(passwordError)}
            aria-describedby={passwordError ? "signin-password-error" : undefined}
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
        {passwordError ? (
          <p
            id="signin-password-error"
            role="alert"
            className="text-xs font-medium text-destructive"
          >
            {passwordError}
          </p>
        ) : null}
      </div>

      <Button type="submit" variant="accent" size="lg" className="w-full" disabled={isPending}>
        {isPending ? (
          <>
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            Giriş yapılıyor...
          </>
        ) : (
          <>
            <LogIn className="h-4 w-4" aria-hidden="true" />
            Giriş Yap
          </>
        )}
      </Button>
    </form>
  );
}
