import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";
import { createServerClient } from "@supabase/ssr";
import { parseTurkishAmountToMinor } from "../lib/finance/format";
import { updateSession } from "../lib/supabase/proxy";

vi.mock("@supabase/ssr", () => ({
  createServerClient: vi.fn(),
}));

const SYNTHETIC_SUPABASE_URL = "https://synthetic-project.supabase.invalid";
const SYNTHETIC_PUBLISHABLE_KEY = "sb_publishable_synthetic_qa_key";

const PROTECTED_ROUTES = [
  "/dashboard",
  "/asistan",
  "/islemler",
  "/butce",
  "/raporlar",
  "/ayarlar",
] as const;

describe("Protected dashboard route protection via updateSession", () => {
  const originalUrl = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const originalKey = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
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
    if (originalKey === undefined) {
      delete process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
    } else {
      process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY = originalKey;
    }
  });

  function mockClaims(claims: Record<string, unknown> | null): void {
    mockedCreateServerClient.mockImplementation(() => {
      return {
        auth: {
          getClaims: vi.fn(async () => ({
            data: claims ? { claims } : null,
            error: null,
          })),
        },
      } as unknown as ReturnType<typeof createServerClient>;
    });
  }

  it.each(PROTECTED_ROUTES)(
    "redirects unauthenticated requests on %s to /giris?next=...",
    async (routePath) => {
      mockClaims(null);

      const request = new NextRequest(`http://localhost:3000${routePath}`);
      const response = await updateSession(request);

      expect(response.status).toBe(307);
      const location = response.headers.get("location");
      expect(location).not.toBeNull();
      const redirectUrl = new URL(location ?? "");
      expect(redirectUrl.pathname).toBe("/giris");
      expect(redirectUrl.searchParams.get("next")).toBe(routePath);
      expect(response.headers.get("cache-control")).toContain("no-store");
    },
  );

  it("preserves query string on protected route redirect", async () => {
    mockClaims(null);

    const request = new NextRequest("http://localhost:3000/islemler?currency=TRY");
    const response = await updateSession(request);

    expect(response.status).toBe(307);
    const redirectUrl = new URL(response.headers.get("location") ?? "");
    expect(redirectUrl.pathname).toBe("/giris");
    expect(redirectUrl.searchParams.get("next")).toBe("/islemler?currency=TRY");
  });

  it.each(PROTECTED_ROUTES)(
    "allows authenticated requests on %s to proceed",
    async (routePath) => {
      mockClaims({
        sub: "11111111-1111-4111-8111-111111111111",
        role: "authenticated",
      });

      const request = new NextRequest(`http://localhost:3000${routePath}`);
      const response = await updateSession(request);

      expect(response.status).toBe(200);
      expect(response.headers.get("location")).toBeNull();
    },
  );
});

describe("parseTurkishAmountToMinor", () => {
  it("parses valid Turkish formatted amounts into exact integer minor units", () => {
    expect(parseTurkishAmountToMinor("52.000")).toBe(5_200_000);
    expect(parseTurkishAmountToMinor("1.250,50")).toBe(125_050);
    expect(parseTurkishAmountToMinor("1250,5")).toBe(125_050);
    expect(parseTurkishAmountToMinor("500")).toBe(50_000);
    expect(parseTurkishAmountToMinor("0,00")).toBe(0);
    expect(parseTurkishAmountToMinor("  1.000.000,99  ")).toBe(100_000_099);
  });

  it("rejects negative, empty, ambiguous dot-decimal, and invalid inputs", () => {
    const invalidInputs = [
      "",
      "   ",
      "-500",
      "+500",
      "-1.250,50",
      "12.34",
      "1.250,123",
      "abc",
      "52 000",
      "1,250.50",
      "12,34,56",
    ];

    for (const raw of invalidInputs) {
      expect(parseTurkishAmountToMinor(raw)).toBeNull();
    }
  });
});
