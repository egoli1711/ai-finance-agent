"use server";

import { revalidatePath } from "next/cache";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import {
  type AuthActionState,
  resetPasswordRequestSchema,
  sanitizeRedirectPath,
  signInSchema,
  signUpSchema,
  toFieldErrors,
  updatePasswordSchema,
  updateProfileSchema,
} from "@/lib/auth/schemas";
import { hasSupabasePublicEnv } from "@/lib/supabase/env";
import { createClient } from "@/lib/supabase/server";

const SAFE_HOST_PATTERN = /^[a-zA-Z0-9.:[\]-]+$/;
const MISSING_ENV_MESSAGE =
  "Kimlik doğrulama servisi henüz yapılandırılmadı. Lütfen yöneticinizle iletişime geçin.";

function getStringField(formData: FormData, key: string): string {
  const value = formData.get(key);
  return typeof value === "string" ? value : "";
}

async function getRequestOrigin(): Promise<string> {
  const headerStore = await headers();
  const originHeader = headerStore.get("origin")?.trim();

  if (originHeader) {
    try {
      const parsed = new URL(originHeader);
      if (parsed.protocol === "http:" || parsed.protocol === "https:") {
        return parsed.origin;
      }
    } catch {
      // Fall through to forwarded host / host validation.
    }
  }

  const rawHost =
    headerStore.get("x-forwarded-host")?.split(",")[0]?.trim() ??
    headerStore.get("host")?.split(",")[0]?.trim();

  if (rawHost && SAFE_HOST_PATTERN.test(rawHost)) {
    const rawProto = headerStore.get("x-forwarded-proto")?.split(",")[0]?.trim();
    const isLocal = rawHost.startsWith("localhost") || rawHost.startsWith("127.0.0.1");
    const protocol = rawProto === "http" || rawProto === "https" ? rawProto : isLocal ? "http" : "https";
    return `${protocol}://${rawHost}`;
  }

  return "http://localhost:3000";
}

function mapAuthErrorMessage(
  error: { code?: string; status?: number },
  fallback: string,
): string {
  switch (error.code) {
    case "invalid_credentials":
      return "E-posta adresi veya şifre hatalı.";
    case "email_not_confirmed":
      return "E-posta adresiniz henüz doğrulanmadı. Lütfen gelen kutunuzdaki bağlantıya tıklayın.";
    case "user_already_exists":
    case "email_exists":
      return "Bu e-posta adresiyle kayıtlı bir hesap zaten bulunuyor.";
    case "weak_password":
      return "Şifreniz güvenlik ölçütlerini karşılamıyor. Lütfen daha güçlü bir şifre seçin.";
    case "same_password":
      return "Yeni şifreniz mevcut şifrenizden farklı olmalıdır.";
    case "over_email_send_rate_limit":
    case "over_request_rate_limit":
      return "Çok fazla deneme yapıldı. Lütfen birkaç dakika bekleyip tekrar deneyin.";
    case "session_expired":
    case "session_not_found":
      return "Oturumunuzun süresi doldu. Lütfen tekrar giriş yapın.";
    default:
      if (error.status === 429) {
        return "Çok fazla istek gönderildi. Lütfen kısa bir süre sonra tekrar deneyin.";
      }
      return fallback;
  }
}

export async function signInAction(
  _prevState: AuthActionState,
  formData: FormData,
): Promise<AuthActionState> {
  const parsed = signInSchema.safeParse({
    email: getStringField(formData, "email"),
    password: getStringField(formData, "password"),
  });

  if (!parsed.success) {
    return {
      status: "error",
      message: "Lütfen form alanlarını kontrol edin.",
      fieldErrors: toFieldErrors(parsed.error),
    };
  }

  if (!hasSupabasePublicEnv()) {
    return {
      status: "error",
      message: MISSING_ENV_MESSAGE,
    };
  }

  const nextPath = sanitizeRedirectPath(getStringField(formData, "next"));
  let signInFailed = false;
  let errorMessage = "Giriş işlemi tamamlanamadı. Lütfen tekrar deneyin.";

  try {
    const supabase = await createClient();
    const { error } = await supabase.auth.signInWithPassword({
      email: parsed.data.email,
      password: parsed.data.password,
    });

    if (error) {
      signInFailed = true;
      errorMessage = mapAuthErrorMessage(
        error,
        "E-posta adresi veya şifre doğrulanamadı. Lütfen bilgilerinizi kontrol edin.",
      );
    }
  } catch {
    signInFailed = true;
  }

  if (signInFailed) {
    return {
      status: "error",
      message: errorMessage,
    };
  }

  revalidatePath("/", "layout");
  redirect(nextPath);
}

export async function signUpAction(
  _prevState: AuthActionState,
  formData: FormData,
): Promise<AuthActionState> {
  const parsed = signUpSchema.safeParse({
    displayName: getStringField(formData, "displayName"),
    email: getStringField(formData, "email"),
    password: getStringField(formData, "password"),
    confirmPassword: getStringField(formData, "confirmPassword"),
  });

  if (!parsed.success) {
    return {
      status: "error",
      message: "Lütfen form alanlarını kontrol edin.",
      fieldErrors: toFieldErrors(parsed.error),
    };
  }

  if (!hasSupabasePublicEnv()) {
    return {
      status: "error",
      message: MISSING_ENV_MESSAGE,
    };
  }

  let hasActiveSession = false;

  try {
    const origin = await getRequestOrigin();
    const supabase = await createClient();
    const { data, error } = await supabase.auth.signUp({
      email: parsed.data.email,
      password: parsed.data.password,
      options: {
        data: {
          display_name: parsed.data.displayName,
        },
        emailRedirectTo: `${origin}/auth/callback?next=/dashboard`,
      },
    });

    if (error) {
      return {
        status: "error",
        message: mapAuthErrorMessage(
          error,
          "Hesap oluşturulamadı. Bilgilerinizi kontrol edip tekrar deneyin.",
        ),
      };
    }

    hasActiveSession = Boolean(data.session);
  } catch {
    return {
      status: "error",
      message: "Kayıt işlemi sırasında beklenmeyen bir sorun oluştu. Lütfen tekrar deneyin.",
    };
  }

  if (hasActiveSession) {
    revalidatePath("/", "layout");
    redirect("/dashboard");
  }

  return {
    status: "success",
    message:
      "Hesabınız oluşturuldu. Giriş yapabilmeniz için e-posta adresinize gönderilen doğrulama bağlantısına tıklayın.",
  };
}

export async function resetPasswordRequestAction(
  _prevState: AuthActionState,
  formData: FormData,
): Promise<AuthActionState> {
  const parsed = resetPasswordRequestSchema.safeParse({
    email: getStringField(formData, "email"),
  });

  if (!parsed.success) {
    return {
      status: "error",
      message: "Lütfen geçerli bir e-posta adresi girin.",
      fieldErrors: toFieldErrors(parsed.error),
    };
  }

  if (!hasSupabasePublicEnv()) {
    return {
      status: "error",
      message: MISSING_ENV_MESSAGE,
    };
  }

  try {
    const origin = await getRequestOrigin();
    const supabase = await createClient();
    const { error } = await supabase.auth.resetPasswordForEmail(parsed.data.email, {
      redirectTo: `${origin}/auth/confirm?next=/sifre-yenile`,
    });

    if (error && (error.code === "over_email_send_rate_limit" || error.status === 429)) {
      return {
        status: "error",
        message: "Çok fazla sıfırlama talebi gönderildi. Lütfen birkaç dakika sonra tekrar deneyin.",
      };
    }
  } catch {
    return {
      status: "error",
      message: "Şifre sıfırlama bağlantısı gönderilirken bir sorun oluştu. Lütfen tekrar deneyin.",
    };
  }

  return {
    status: "success",
    message:
      "E-posta adresiniz sistemde kayıtlıysa, şifre sıfırlama bağlantısı gönderildi. Lütfen gelen kutunuzu ve istenmeyen posta klasörünü kontrol edin.",
  };
}

export async function updatePasswordAction(
  _prevState: AuthActionState,
  formData: FormData,
): Promise<AuthActionState> {
  const parsed = updatePasswordSchema.safeParse({
    password: getStringField(formData, "password"),
    confirmPassword: getStringField(formData, "confirmPassword"),
  });

  if (!parsed.success) {
    return {
      status: "error",
      message: "Lütfen şifre alanlarını kontrol edin.",
      fieldErrors: toFieldErrors(parsed.error),
    };
  }

  if (!hasSupabasePublicEnv()) {
    return {
      status: "error",
      message: MISSING_ENV_MESSAGE,
    };
  }

  let updateFailed = false;
  let errorMessage = "Şifre güncellenemedi. Lütfen tekrar deneyin.";

  try {
    const supabase = await createClient();
    const {
      data: { user },
      error: userError,
    } = await supabase.auth.getUser();

    if (userError || !user) {
      return {
        status: "error",
        message:
          "Şifre yenileme oturumunuz geçerli değil veya süresi dolmuş. Lütfen yeni bir sıfırlama bağlantısı talep edin.",
      };
    }

    const { error } = await supabase.auth.updateUser({
      password: parsed.data.password,
    });

    if (error) {
      updateFailed = true;
      errorMessage = mapAuthErrorMessage(
        error,
        "Şifre güncellenemedi. Yeni bir şifre deneyin veya tekrar giriş yapın.",
      );
    }
  } catch {
    updateFailed = true;
  }

  if (updateFailed) {
    return {
      status: "error",
      message: errorMessage,
    };
  }

  revalidatePath("/dashboard");
  redirect("/dashboard?mesaj=sifre_guncellendi");
}

export async function signOutAction(): Promise<void> {
  if (hasSupabasePublicEnv()) {
    try {
      const supabase = await createClient();
      await supabase.auth.signOut({ scope: "local" });
    } catch {
      // Proceed to redirect even if remote sign-out encounters a transient error.
    }
  }

  revalidatePath("/", "layout");
  redirect("/giris?mesaj=cikis_yapildi");
}

export async function updateProfileAction(
  _prevState: AuthActionState,
  formData: FormData,
): Promise<AuthActionState> {
  const parsed = updateProfileSchema.safeParse({
    displayName: getStringField(formData, "displayName"),
    defaultCurrency: getStringField(formData, "defaultCurrency"),
    timezone: getStringField(formData, "timezone"),
  });

  if (!parsed.success) {
    return {
      status: "error",
      message: "Lütfen profil bilgilerini kontrol edin.",
      fieldErrors: toFieldErrors(parsed.error),
    };
  }

  if (!hasSupabasePublicEnv()) {
    return {
      status: "error",
      message: MISSING_ENV_MESSAGE,
    };
  }

  try {
    const supabase = await createClient();
    const {
      data: { user },
      error: userError,
    } = await supabase.auth.getUser();

    if (userError || !user) {
      return {
        status: "error",
        message: "Oturumunuz doğrulanamadı. Lütfen tekrar giriş yapın.",
      };
    }

    const normalizedDisplayName =
      parsed.data.displayName.length > 0 ? parsed.data.displayName : null;

    const { error } = await supabase
      .from("profiles")
      .update({
        display_name: normalizedDisplayName,
        default_currency: parsed.data.defaultCurrency,
        timezone: parsed.data.timezone,
      })
      .eq("id", user.id);

    if (error) {
      return {
        status: "error",
        message: "Profil bilgileriniz kaydedilemedi. Lütfen daha sonra tekrar deneyin.",
      };
    }
  } catch {
    return {
      status: "error",
      message: "Profil güncellenirken beklenmeyen bir sorun oluştu.",
    };
  }

  revalidatePath("/dashboard");

  return {
    status: "success",
    message: "Profil tercihleriniz başarıyla kaydedildi.",
  };
}
