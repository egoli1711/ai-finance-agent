import { describe, expect, it } from "vitest";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { GET } from "../app/api/health/route";
import { formatMinorCurrency } from "../lib/utils";

describe("Faz 1 Web Smoke Tests", () => {
  it("GET /api/health returns 200 with expected payload and valid ISO timestamp", async () => {
    const response = await GET();
    expect(response.status).toBe(200);
    expect(response.headers.get("Cache-Control")).toBe("no-store");

    const body = (await response.json()) as {
      status: string;
      service: string;
      version: string;
      timestamp: string;
    };

    expect(body.status).toBe("ok");
    expect(body.service).toBe("ai-finance-web");
    expect(body.version).toBe("0.1.0");
    expect(typeof body.timestamp).toBe("string");

    const parsedDate = new Date(body.timestamp);
    expect(Number.isNaN(parsedDate.getTime())).toBe(false);
    expect(parsedDate.toISOString()).toBe(body.timestamp);
  });

  it("formatMinorCurrency formats Turkish minor-unit TRY, USD, and EUR values accurately", () => {
    expect(formatMinorCurrency(5200050, "TRY")).toBe("₺52.000,50");
    expect(formatMinorCurrency(0, "TRY")).toBe("₺0,00");
    expect(formatMinorCurrency(-0, "TRY")).toBe("₺0,00");
    expect(formatMinorCurrency(-125050, "TRY")).toBe("-₺1.250,50");

    const usdFormatted = formatMinorCurrency(19995, "USD");
    expect(usdFormatted).toContain("199,95");
    expect(usdFormatted).toContain("$");

    const eurFormatted = formatMinorCurrency(250075, "EUR");
    expect(eurFormatted).toContain("2.500,75");
    expect(eurFormatted).toContain("€");
  });

  it("zod 4 + @hookform/resolvers/zod validates a synthetic Turkish transaction schema", async () => {
    const syntheticTransactionSchema = z.object({
      description: z.string().trim().min(2, "Açıklama en az 2 karakter olmalıdır."),
      amountMinor: z.number().int().positive("Tutar sıfırdan büyük tamsayı kuruş olmalıdır."),
      currency: z.enum(["TRY", "USD", "EUR", "GBP"]),
      category: z.enum(["Gıda", "Ulaşım", "Fatura", "Diğer"]),
      transactionDate: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, "Tarih YYYY-AA-GG olmalıdır."),
    });

    type SyntheticTransactionInput = z.infer<typeof syntheticTransactionSchema>;
    const resolver = zodResolver(syntheticTransactionSchema);

    const validInput: SyntheticTransactionInput = {
      description: "Sentetik Market Alışverişi",
      amountMinor: 5200050,
      currency: "TRY",
      category: "Gıda",
      transactionDate: "2026-03-15",
    };

    const validResult = await resolver(validInput, undefined, {
      fields: {},
      shouldUseNativeValidation: false,
    });

    expect(validResult.errors).toEqual({});
    expect(validResult.values).toEqual(validInput);

    const invalidInput = {
      description: "A",
      amountMinor: -100,
      currency: "TRY",
      category: "Gıda",
      transactionDate: "15-03-2026",
    } as unknown as SyntheticTransactionInput;

    const invalidResult = await resolver(invalidInput, undefined, {
      fields: {},
      shouldUseNativeValidation: false,
    });

    expect(invalidResult.values).toEqual({});
    expect(invalidResult.errors.description).toBeDefined();
    expect(invalidResult.errors.amountMinor).toBeDefined();
    expect(invalidResult.errors.transactionDate).toBeDefined();
  });
});
