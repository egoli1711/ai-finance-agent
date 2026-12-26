import type { EmailOtpType } from "@supabase/supabase-js";
import { type NextRequest, NextResponse } from "next/server";
import { sanitizeRedirectPath } from "@/lib/auth/schemas";
import { hasSupabasePublicEnv } from "@/lib/supabase/env";
import { createClient } from "@/lib/supabase/server";

const SAFE_HOST_PATTERN = /^[a-zA-Z0-9.:[\]-]+$/;

const ALLOWED_OTP_TYPES = new Set<EmailOtpType>([
  "signup",
  "invite",
  "magiclink",
  "recovery",
  "email_change",
  "email",
]);

function isEmailOtpType(value: string | null): value is EmailOtpType {
  return value !== null && ALLOWED_OTP_TYPES.has(value as EmailOtpType);
}

function buildRedirectResponse(target: URL): NextResponse {
  const response = NextResponse.redirect(target);
  response.headers.set("Cache-Control", "private, no-cache, no-store, must-revalidate, max-age=0");
  response.headers.set("Expires", "0");
  response.headers.set("Pragma", "no-cache");
  return response;
}

function getSafeRedirectOrigin(request: NextRequest): string {
  const forwardedHost = request.headers.get("x-forwarded-host")?.split(",")[0]?.trim();
  const isLocalEnv = process.env.NODE_ENV === "development";

  if (!isLocalEnv && forwardedHost && SAFE_HOST_PATTERN.test(forwardedHost)) {
    const rawProto = request.headers.get("x-forwarded-proto")?.split(",")[0]?.trim();
    const protocol = rawProto === "http" ? "http" : "https";
    return `${protocol}://${forwardedHost}`;
  }

  return request.nextUrl.origin;
}

export async function GET(request: NextRequest): Promise<NextResponse> {
  const { searchParams } = request.nextUrl;
  const tokenHash = searchParams.get("token_hash");
  const rawType = searchParams.get("type");
  const rawNext = searchParams.get("next");
  const origin = getSafeRedirectOrigin(request);

  if (!hasSupabasePublicEnv()) {
    const errorUrl = new URL("/giris", origin);
    errorUrl.searchParams.set("error", "yapilandirma_eksik");
    return buildRedirectResponse(errorUrl);
  }

  if (tokenHash && isEmailOtpType(rawType)) {
    const supabase = await createClient();
    const { error } = await supabase.auth.verifyOtp({
      token_hash: tokenHash,
      type: rawType,
    });

    if (!error) {
      const targetPath = rawType === "recovery" ? "/sifre-yenile" : sanitizeRedirectPath(rawNext);
      return buildRedirectResponse(new URL(targetPath, origin));
    }
  }

  const errorUrl = new URL("/giris", origin);
  errorUrl.searchParams.set("error", "dogrulama_basarisiz");
  return buildRedirectResponse(errorUrl);
}
