import { z } from "zod";
import type { CurrencyCode } from "@ai-finance/shared-contracts";

export const DEFAULT_REDIRECT_PATH = "/dashboard";

export const SUPPORTED_CURRENCIES: readonly CurrencyCode[] = ["TRY", "USD", "EUR", "GBP"] as const;

export const CURRENCY_OPTIONS: readonly { value: CurrencyCode; label: string }[] = [
  { value: "TRY", label: "TRY — Türk Lirası (₺)" },
  { value: "USD", label: "USD — ABD Doları ($)" },
  { value: "EUR", label: "EUR — Euro (€)" },
  { value: "GBP", label: "GBP — İngiliz Sterlini (£)" },
] as const;

export const TIMEZONE_OPTIONS: readonly { value: string; label: string }[] = [
  { value: "Europe/Istanbul", label: "Europe/Istanbul (UTC+3)" },
  { value: "UTC", label: "UTC (UTC+0)" },
  { value: "Europe/London", label: "Europe/London" },
  { value: "Europe/Berlin", label: "Europe/Berlin" },
  { value: "Europe/Paris", label: "Europe/Paris" },
  { value: "America/New_York", label: "America/New_York" },
  { value: "America/Los_Angeles", label: "America/Los_Angeles" },
] as const;

const CONTROL_CHAR_PATTERN = /[\u0000-\u001F\u007F]/;

function isValidTimeZone(value: string): boolean {
  try {
    Intl.DateTimeFormat("tr-TR", { timeZone: value });
    return true;
  } catch {
    return false;
  }
}

/**
 * Strictly sanitizes post-authentication redirect targets so only safe
 * same-origin relative paths starting with a single "/" are accepted.
 */
export function sanitizeRedirectPath(next: string | null | undefined): string {
  if (typeof next !== "string") {
    return DEFAULT_REDIRECT_PATH;
  }

  const trimmed = next.trim();
  if (trimmed.length === 0) {
    return DEFAULT_REDIRECT_PATH;
  }

  if (
    !trimmed.startsWith("/") ||
    trimmed.startsWith("//") ||
    trimmed.startsWith("/\\") ||
    trimmed.includes("\\") ||
    trimmed.includes("://") ||
    CONTROL_CHAR_PATTERN.test(trimmed)
  ) {
    return DEFAULT_REDIRECT_PATH;
  }

  try {
    const decoded = decodeURIComponent(trimmed);
    if (
      !decoded.startsWith("/") ||
      decoded.startsWith("//") ||
      decoded.startsWith("/\\") ||
      decoded.includes("\\") ||
      CONTROL_CHAR_PATTERN.test(decoded)
    ) {
      return DEFAULT_REDIRECT_PATH;
    }
  } catch {
    return DEFAULT_REDIRECT_PATH;
  }

  try {
    const parsed = new URL(trimmed, "http://localhost");
    if (
      parsed.origin !== "http://localhost" ||
      !parsed.pathname.startsWith("/") ||
      parsed.pathname.startsWith("//")
    ) {
      return DEFAULT_REDIRECT_PATH;
    }

    return `${parsed.pathname}${parsed.search}${parsed.hash}`;
  } catch {
    return DEFAULT_REDIRECT_PATH;
  }
}

const emailField = z
  .string()
  .trim()
  .min(1, "E-posta adresi zorunludur.")
  .max(254, "E-posta adresi en fazla 254 karakter olabilir.")
  .email("Geçerli bir e-posta adresi girin.");

const strongPasswordField = z
  .string()
  .min(8, "Şifre en az 8 karakter olmalıdır.")
  .max(128, "Şifre en fazla 128 karakter olabilir.");

export const signInSchema = z.object({
  email: emailField,
  password: z
    .string()
    .min(1, "Şifre zorunludur.")
    .max(128, "Şifre en fazla 128 karakter olabilir."),
});

export type SignInInput = z.infer<typeof signInSchema>;

export const signUpSchema = z
  .object({
    displayName: z
      .string()
      .trim()
      .min(2, "Ad soyad en az 2 karakter olmalıdır.")
      .max(80, "Ad soyad en fazla 80 karakter olabilir."),
    email: emailField,
    password: strongPasswordField,
    confirmPassword: z.string().min(1, "Şifre tekrarı zorunludur."),
  })
  .refine((data) => data.password === data.confirmPassword, {
    message: "Şifreler birbiriyle eşleşmiyor.",
    path: ["confirmPassword"],
  });

export type SignUpInput = z.infer<typeof signUpSchema>;

export const resetPasswordRequestSchema = z.object({
  email: emailField,
});

export type ResetPasswordRequestInput = z.infer<typeof resetPasswordRequestSchema>;

export const updatePasswordSchema = z
  .object({
    password: strongPasswordField,
    confirmPassword: z.string().min(1, "Şifre tekrarı zorunludur."),
  })
  .refine((data) => data.password === data.confirmPassword, {
    message: "Şifreler birbiriyle eşleşmiyor.",
    path: ["confirmPassword"],
  });

export type UpdatePasswordInput = z.infer<typeof updatePasswordSchema>;

export const updateProfileSchema = z.object({
  displayName: z
    .string()
    .trim()
    .max(80, "Görünen ad en fazla 80 karakter olabilir.")
    .refine(
      (value) => value.length === 0 || value.length >= 2,
      "Görünen ad boş bırakılabilir veya en az 2 karakter olmalıdır.",
    ),
  defaultCurrency: z.enum(["TRY", "USD", "EUR", "GBP"], {
    message: "Desteklenen bir para birimi seçin.",
  }),
  timezone: z
    .string()
    .trim()
    .min(1, "Saat dilimi zorunludur.")
    .max(64, "Saat dilimi değeri çok uzun.")
    .refine(isValidTimeZone, "Geçerli bir IANA saat dilimi seçin."),
});

export type UpdateProfileInput = z.infer<typeof updateProfileSchema>;

export interface AuthActionState {
  status: "idle" | "error" | "success";
  message?: string;
  fieldErrors?: Record<string, string[]>;
}

export const INITIAL_AUTH_ACTION_STATE: AuthActionState = {
  status: "idle",
};

/**
 * Converts a ZodError into a typed Record mapping top-level field names to Turkish messages.
 */
export function toFieldErrors(error: z.ZodError): Record<string, string[]> {
  const fieldErrors: Record<string, string[]> = {};

  for (const issue of error.issues) {
    const key = issue.path[0];
    if (typeof key !== "string" && typeof key !== "number") {
      continue;
    }
    const fieldName = String(key);
    const existing = fieldErrors[fieldName] ?? [];
    existing.push(issue.message);
    fieldErrors[fieldName] = existing;
  }

  return fieldErrors;
}
