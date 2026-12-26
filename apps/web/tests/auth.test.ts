import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";
import { createServerClient } from "@supabase/ssr";
import {
  DEFAULT_REDIRECT_PATH,
  resetPasswordRequestSchema,
  sanitizeRedirectPath,
  signInSchema,
  signUpSchema,
  toFieldErrors,
  updatePasswordSchema,
  updateProfileSchema,
} from "../lib/auth/schemas";
import { updateSession } from "../lib/supabase/proxy";

vi.mock("@supabase/ssr", () => ({
  createServerClient: vi.fn(),
}));

const SYNTHETIC_SUPABASE_URL = "https://synthetic-project.supabase.invalid";
const SYNTHETIC_PUBLISHABLE_KEY = "sb_publishable_synthetic_qa_key";
const SYNTHETIC_EMAIL = "qa-synthetic@example.invalid";

describe("sanitizeRedirectPath", () => {
  it("allows safe same-origin relative paths", () => {
    expect(sanitizeRedirectPath("/dashboard")).toBe("/dashboard");
    expect(sanitizeRedirectPath("/dashboard?tab=profil")).toBe("/dashboard?tab=profil");
    expect(sanitizeRedirectPath("/dashboard/ayarlar#guvenlik")).toBe(
      "/dashboard/ayarlar#guvenlik",
    );
  });

  it("blocks open redirects, protocol-relative URLs, backslashes, encoded slashes, and control characters", () => {
    const unsafeTargets: Array<string | null | undefined> = [
      null,
      undefined,
      "",
      "   ",
      "https://evil.com",
      "http://evil.com/dashboard",
      "//evil.com",
      "/\\evil.com",
      "%2f%2fevil.com",
      "%2F%2Fevil.com",
      "/%2f/evil.com",
      "/dashboard\u0000",
      "/dashboard\r\nLocation: https://evil.com",
      "javascript:alert(1)",
    ];

    for (const target of unsafeTargets) {
      expect(sanitizeRedirectPath(target)).toBe(DEFAULT_REDIRECT_PATH);
    }
  });
});

describe("Auth Zod Schemas (Turkish validation messages)", () => {
  it("validates signInSchema and rejects invalid email or empty password in Turkish", () => {
    const valid = signInSchema.safeParse({
      email: `  ${SYNTHETIC_EMAIL}  `,
      password: "SyntheticPassword123!",
    });
    expect(valid.success).toBe(true);
    if (valid.success) {
      expect(valid.data.email).toBe(SYNTHETIC_EMAIL);
    }

    const invalid = signInSchema.safeParse({
      email: "gecersiz-eposta",
      password: "",
    });
    expect(invalid.success).toBe(false);
    if (!invalid.success) {
      const errors = toFieldErrors(invalid.error);
      expect(errors.email).toContain("Geçerli bir e-posta adresi girin.");
      expect(errors.password).toContain("Şifre zorunludur.");
    }
  });

  it("validates signUpSchema and rejects short password or mismatched confirmPassword", () => {
    const valid = signUpSchema.safeParse({
      displayName: "Sentetik Kullanıcı",
      email: SYNTHETIC_EMAIL,
      password: "SyntheticPassword123!",
      confirmPassword: "SyntheticPassword123!",
    });
    expect(valid.success).toBe(true);

    const invalid = signUpSchema.safeParse({
      displayName: "A",
      email: "not-an-email",
      password: "kisa",
      confirmPassword: "farkli-sifre",
    });
    expect(invalid.success).toBe(false);
    if (!invalid.success) {
      const errors = toFieldErrors(invalid.error);
      expect(errors.displayName).toContain("Ad soyad en az 2 karakter olmalıdır.");
      expect(errors.email).toContain("Geçerli bir e-posta adresi girin.");
      expect(errors.password).toContain("Şifre en az 8 karakter olmalıdır.");
      expect(errors.confirmPassword).toContain("Şifreler birbiriyle eşleşmiyor.");
    }
  });

  it("validates resetPasswordRequestSchema", () => {
    expect(resetPasswordRequestSchema.safeParse({ email: SYNTHETIC_EMAIL }).success).toBe(true);

    const invalid = resetPasswordRequestSchema.safeParse({ email: "hatali" });
    expect(invalid.success).toBe(false);
    if (!invalid.success) {
      const errors = toFieldErrors(invalid.error);
      expect(errors.email).toContain("Geçerli bir e-posta adresi girin.");
    }
  });

  it("validates updatePasswordSchema for matching strong passwords and mismatches", () => {
    expect(
      updatePasswordSchema.safeParse({
        password: "NewSyntheticPassword123!",
        confirmPassword: "NewSyntheticPassword123!",
      }).success,
    ).toBe(true);

    const invalid = updatePasswordSchema.safeParse({
      password: "123",
      confirmPassword: "456",
    });
    expect(invalid.success).toBe(false);
    if (!invalid.success) {
      const errors = toFieldErrors(invalid.error);
      expect(errors.password).toContain("Şifre en az 8 karakter olmalıdır.");
      expect(errors.confirmPassword).toContain("Şifreler birbiriyle eşleşmiyor.");
    }
  });

  it("validates updateProfileSchema and rejects unsupported currency or invalid timezone", () => {
    expect(
      updateProfileSchema.safeParse({
        displayName: "Sentetik Profil",
        defaultCurrency: "TRY",
        timezone: "Europe/Istanbul",
      }).success,
    ).toBe(true);

    const invalid = updateProfileSchema.safeParse({
      displayName: "X",
      defaultCurrency: "JPY",
      timezone: "Invalid/Timezone_Place",
    });
    expect(invalid.success).toBe(false);
    if (!invalid.success) {
      const errors = toFieldErrors(invalid.error);
      expect(errors.displayName).toContain(
        "Görünen ad boş bırakılabilir veya en az 2 karakter olmalıdır.",
      );
      expect(errors.defaultCurrency).toContain("Desteklenen bir para birimi seçin.");
      expect(errors.timezone).toContain("Geçerli bir IANA saat dilimi seçin.");
    }
  });
});

describe("updateSession route protection & cookie/header propagation", () => {
  const originalUrl = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const originalPublishableKey = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
  const mockedCreateServerClient = vi.mocked(createServerClient);

  beforeEach(() => {
    vi.clearAllMocks();
    process.env.NEXT_PUBLIC_SUPABASE_URL = SYNTHETIC_SUPABASE_URL;
    process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY = SYNTHETIC_PUBLISHABLE_KEY;
  });

  afterEach(() => {
    if (originalUrl === undefined) {
      delete process.env.NEXT_PUBLIC_SUPABASE_URL;
    } else {
      process.env.NEXT_PUBLIC_SUPABASE_URL = originalUrl;
    }

    if (originalPublishableKey === undefined) {
      delete process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
    } else {
      process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY = originalPublishableKey;
    }
  });

  function mockSupabaseSession(options: {
    claims: Record<string, unknown> | null;
    refreshedCookies?: Array<{
      name: string;
      value: string;
      options?: Record<string, unknown>;
    }>;
    cacheHeaders?: Record<string, string>;
  }): void {
    mockedCreateServerClient.mockImplementation((_url, _key, clientOptions) => {
      const cookieAdapter = clientOptions.cookies as {
        getAll: () => Array<{ name: string; value: string }>;
        setAll?: (
          cookiesToSet: Array<{
            name: string;
            value: string;
            options?: Record<string, unknown>;
          }>,
          headers?: Record<string, string>,
        ) => void;
      };

      return {
        auth: {
          getClaims: vi.fn(async () => {
            if (options.refreshedCookies && cookieAdapter.setAll) {
              cookieAdapter.setAll(options.refreshedCookies, options.cacheHeaders);
            }
            return {
              data: options.claims ? { claims: options.claims } : null,
              error: null,
            };
          }),
        },
      } as unknown as ReturnType<typeof createServerClient>;
    });
  }

  it("redirects unauthenticated /dashboard requests to /giris?next=%2Fdashboard", async () => {
    mockSupabaseSession({ claims: null });

    const request = new NextRequest("http://localhost:3000/dashboard");
    const response = await updateSession(request);

    expect(response.status).toBe(307);
    const location = response.headers.get("location");
    expect(location).not.toBeNull();
    const redirectUrl = new URL(location ?? "");
    expect(redirectUrl.pathname).toBe("/giris");
    expect(redirectUrl.searchParams.get("next")).toBe("/dashboard");
    expect(response.headers.get("cache-control")).toContain("no-store");
  });

  it("passes through authenticated /dashboard requests while preserving cookies and Cache-Control headers", async () => {
    mockSupabaseSession({
      claims: {
        sub: "11111111-1111-4111-8111-111111111111",
        role: "authenticated",
      },
      refreshedCookies: [
        {
          name: "sb-synthetic-auth-token",
          value: "synthetic-refreshed-session",
          options: { path: "/", httpOnly: true, sameSite: "lax" },
        },
      ],
      cacheHeaders: {
        "Cache-Control": "private, no-store, max-age=0",
      },
    });

    const request = new NextRequest("http://localhost:3000/dashboard");
    const response = await updateSession(request);

    expect(response.status).toBe(200);
    expect(response.headers.get("location")).toBeNull();
    expect(response.cookies.get("sb-synthetic-auth-token")?.value).toBe(
      "synthetic-refreshed-session",
    );
    expect(response.headers.get("cache-control")).toBe("private, no-store, max-age=0");
  });

  it("redirects authenticated /giris requests to /dashboard", async () => {
    mockSupabaseSession({
      claims: {
        sub: "11111111-1111-4111-8111-111111111111",
        role: "authenticated",
      },
      refreshedCookies: [
        {
          name: "sb-synthetic-auth-token",
          value: "synthetic-session-cookie",
          options: { path: "/" },
        },
      ],
      cacheHeaders: {
        "Cache-Control": "private, no-store",
      },
    });

    const request = new NextRequest("http://localhost:3000/giris");
    const response = await updateSession(request);

    expect(response.status).toBe(307);
    const location = response.headers.get("location");
    expect(location).not.toBeNull();
    const redirectUrl = new URL(location ?? "");
    expect(redirectUrl.pathname).toBe("/dashboard");
    expect(response.cookies.get("sb-synthetic-auth-token")?.value).toBe(
      "synthetic-session-cookie",
    );
    expect(response.headers.get("cache-control")).toBe("private, no-store");
  });

  it("allows unauthenticated public routes / and /api/health to pass through", async () => {
    mockSupabaseSession({ claims: null });

    const homeRes = await updateSession(new NextRequest("http://localhost:3000/"));
    expect(homeRes.status).toBe(200);
    expect(homeRes.headers.get("location")).toBeNull();

    const healthRes = await updateSession(new NextRequest("http://localhost:3000/api/health"));
    expect(healthRes.status).toBe(200);
    expect(healthRes.headers.get("location")).toBeNull();
  });
});
