import type {
  CurrencyCode,
  DifficultyLevel,
  MinorAmount,
  RecommendationStatus,
  RiskSeverity,
  TransactionSource,
  TransactionType,
} from "@ai-finance/shared-contracts";

const MAX_SAFE_MINOR = BigInt(Number.MAX_SAFE_INTEGER);

/** Standard 16 Turkish system category slugs seeded in Supabase. */
export const CATEGORY_LABELS_TR: Readonly<Record<string, string>> = {
  "konut-kira": "Konut / Kira",
  faturalar: "Faturalar",
  "market-gida": "Market / Gıda",
  "restoran-disarida-yemek": "Restoran / Dışarıda Yemek",
  ulasim: "Ulaşım",
  saglik: "Sağlık",
  egitim: "Eğitim",
  "cocuk-aile": "Çocuk / Aile",
  "giyim-kisisel-bakim": "Giyim / Kişisel Bakım",
  eglence: "Eğlence",
  abonelikler: "Abonelikler",
  "borc-kredi-odemesi": "Borç / Kredi Ödemesi",
  tasarruf: "Tasarruf",
  "vergi-resmi-odeme": "Vergi / Resmi Ödeme",
  diger: "Diğer",
  "gelir-maas": "Gelir / Maaş",
};

export const CATEGORY_OPTIONS_TR: readonly { slug: string; label: string }[] = Object.entries(
  CATEGORY_LABELS_TR,
).map(([slug, label]) => ({ slug, label }));

export const CATEGORY_CHART_COLORS: Readonly<Record<string, string>> = {
  "konut-kira": "#0f172a",
  faturalar: "#0284c7",
  "market-gida": "#059669",
  "restoran-disarida-yemek": "#d97706",
  ulasim: "#4f46e5",
  saglik: "#e11d48",
  egitim: "#7c3aed",
  "cocuk-aile": "#db2777",
  "giyim-kisisel-bakim": "#c026d3",
  eglence: "#ea580c",
  abonelikler: "#9333ea",
  "borc-kredi-odemesi": "#dc2626",
  tasarruf: "#0d9488",
  "vergi-resmi-odeme": "#57534e",
  diger: "#64748b",
  "gelir-maas": "#16a34a",
};

const FALLBACK_CHART_PALETTE: readonly string[] = [
  "#2563eb",
  "#059669",
  "#d97706",
  "#7c3aed",
  "#e11d48",
  "#0d9488",
  "#4f46e5",
  "#ea580c",
];

export function getCategoryLabelTr(slug: string | null | undefined): string {
  if (!slug) {
    return "Kategorisiz";
  }
  return CATEGORY_LABELS_TR[slug] ?? slug;
}

export function getCategoryColor(slug: string, index = 0): string {
  return (
    CATEGORY_CHART_COLORS[slug] ??
    FALLBACK_CHART_PALETTE[index % FALLBACK_CHART_PALETTE.length] ??
    "#2563eb"
  );
}

export const TX_TYPE_LABELS_TR: Readonly<Record<TransactionType, string>> = {
  income: "Gelir",
  expense: "Gider",
  debt_payment: "Borç Ödemesi",
  saving: "Tasarruf",
};

export const TX_SOURCE_LABELS_TR: Readonly<Record<TransactionSource, string>> = {
  manual: "Manuel",
  ai_extraction: "AI Çıkarımı",
  csv_import: "CSV İçe Aktarma",
};

export const RISK_SEVERITY_LABELS_TR: Readonly<Record<RiskSeverity, string>> = {
  info: "Bilgi",
  low: "Düşük",
  medium: "Orta",
  high: "Yüksek",
};

export const DIFFICULTY_LABELS_TR: Readonly<Record<DifficultyLevel, string>> = {
  easy: "Kolay",
  medium: "Orta",
  hard: "Zor",
};

export const RECOMMENDATION_STATUS_LABELS_TR: Readonly<Record<RecommendationStatus, string>> = {
  pending: "Beklemede",
  accepted: "Kabul Edildi",
  rejected: "Reddedildi",
  deferred: "Ertelendi",
};

export const CURRENCY_SYMBOLS: Readonly<Record<CurrencyCode, string>> = {
  TRY: "₺",
  USD: "$",
  EUR: "€",
  GBP: "£",
};

export const MONTH_LABELS_TR: readonly string[] = [
  "Ocak",
  "Şubat",
  "Mart",
  "Nisan",
  "Mayıs",
  "Haziran",
  "Temmuz",
  "Ağustos",
  "Eylül",
  "Ekim",
  "Kasım",
  "Aralık",
] as const;

export const AI_DISCLAIMER_TR =
  "Bu platform eğitim ve kişisel bütçe farkındalığı amaçlıdır; lisanslı yatırım, vergi veya hukuk danışmanlığı sunmaz. AI tarafından üretilen açıklamalar ve öneriler kullanıcı kontrolü gerektirir.";

const INTEGER_GROUPED_PATTERN = /^\d{1,3}(\.\d{3})*$/;
const PLAIN_DIGITS_PATTERN = /^\d+$/;
const FRACTION_PATTERN = /^\d{1,2}$/;

/**
 * Parses a Turkish-formatted non-negative monetary amount string into integer
 * minor units (e.g. kurus for TRY) using BigInt with zero floating-point drift.
 *
 * Accepted examples: "52.000", "1.250,50", "1250,5", "500", "0,00".
 * Rejects negatives, empty strings, ambiguous dot decimals, and invalid chars.
 */
export function parseTurkishAmountToMinor(input: string): MinorAmount | null {
  const trimmed = input.trim();
  if (trimmed.length === 0) {
    return null;
  }

  // Reject signs, spaces inside the number, letters, or unexpected symbols.
  if (!/^[0-9.,]+$/.test(trimmed)) {
    return null;
  }

  const hasDot = trimmed.includes(".");
  const hasComma = trimmed.includes(",");

  let integerPart = "";
  let fractionPart = "";

  if (hasDot && hasComma) {
    const commaParts = trimmed.split(",");
    if (commaParts.length !== 2) {
      return null;
    }
    const left = commaParts[0] ?? "";
    const right = commaParts[1] ?? "";
    if (!INTEGER_GROUPED_PATTERN.test(left) || !FRACTION_PATTERN.test(right)) {
      return null;
    }
    integerPart = left.replaceAll(".", "");
    fractionPart = right;
  } else if (hasComma) {
    const commaParts = trimmed.split(",");
    if (commaParts.length !== 2) {
      return null;
    }
    const left = commaParts[0] ?? "";
    const right = commaParts[1] ?? "";
    if (!PLAIN_DIGITS_PATTERN.test(left) || !FRACTION_PATTERN.test(right)) {
      return null;
    }
    integerPart = left;
    fractionPart = right;
  } else if (hasDot) {
    // Dot is strictly treated as thousands separator in Turkish locale.
    if (!INTEGER_GROUPED_PATTERN.test(trimmed)) {
      return null;
    }
    integerPart = trimmed.replaceAll(".", "");
    fractionPart = "";
  } else {
    if (!PLAIN_DIGITS_PATTERN.test(trimmed)) {
      return null;
    }
    integerPart = trimmed;
    fractionPart = "";
  }

  const paddedFraction = fractionPart.padEnd(2, "0");
  const minorBigInt = BigInt(integerPart) * 100n + BigInt(paddedFraction);

  if (minorBigInt < 0n || minorBigInt > MAX_SAFE_MINOR) {
    return null;
  }

  return Number(minorBigInt);
}

/**
 * Formats integer minor units as an editable Turkish decimal input string
 * (e.g. 125050 -> "1.250,50") without floating-point arithmetic.
 */
export function formatMinorToTurkishInput(amountMinor: MinorAmount): string {
  if (!Number.isSafeInteger(amountMinor) || amountMinor < 0) {
    return "0,00";
  }

  const raw = BigInt(amountMinor);
  const majorStr = (raw / 100n).toString();
  const minorStr = (raw % 100n).toString().padStart(2, "0");
  const groupedMajor = majorStr.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return `${groupedMajor},${minorStr}`;
}

/**
 * Formats a server-provided decimal percentage string (e.g. "39.52") using
 * Turkish formatting ("%39,52"). Returns "—" when null or unparseable.
 */
export function formatPercentTr(value: string | null | undefined): string {
  if (value === null || value === undefined) {
    return "—";
  }

  const trimmed = value.trim();
  if (!/^-?\d+(\.\d+)?$/.test(trimmed)) {
    return "—";
  }

  const isNegative = trimmed.startsWith("-");
  const unsigned = isNegative ? trimmed.slice(1) : trimmed;
  const [intPartRaw = "0", fracPartRaw = ""] = unsigned.split(".");
  const groupedInt = intPartRaw.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  const normalizedFrac = fracPartRaw.slice(0, 2).padEnd(2, "0");

  return `${isNegative ? "-" : ""}%${groupedInt},${normalizedFrac}`;
}

/**
 * Safely parses a server decimal percentage string to a clamped [0, 100] number
 * strictly for CSS progress-bar width rendering (never for authoritative math).
 */
export function clampPercentForBar(value: string | null | undefined): number {
  if (!value) {
    return 0;
  }
  const parsed = Number.parseFloat(value);
  if (!Number.isFinite(parsed)) {
    return 0;
  }
  return Math.max(0, Math.min(100, parsed));
}

const dateFormatter = new Intl.DateTimeFormat("tr-TR", {
  day: "2-digit",
  month: "short",
  year: "numeric",
});

const dateTimeFormatter = new Intl.DateTimeFormat("tr-TR", {
  day: "2-digit",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

export function formatDateTr(isoValue: string | null | undefined): string {
  if (!isoValue) {
    return "—";
  }
  const parsed = new Date(isoValue);
  if (Number.isNaN(parsed.getTime())) {
    return isoValue;
  }
  return dateFormatter.format(parsed);
}

export function formatDateTimeTr(isoValue: string | null | undefined): string {
  if (!isoValue) {
    return "—";
  }
  const parsed = new Date(isoValue);
  if (Number.isNaN(parsed.getTime())) {
    return isoValue;
  }
  return dateTimeFormatter.format(parsed);
}

export function getCurrentPeriodBounds(): { start: string; end: string; year: number; month: number } {
  const now = new Date();
  const year = now.getFullYear();
  const month = now.getMonth() + 1;
  const lastDay = new Date(year, month, 0).getDate();
  const mm = String(month).padStart(2, "0");
  return {
    year,
    month,
    start: `${year}-${mm}-01`,
    end: `${year}-${mm}-${String(lastDay).padStart(2, "0")}`,
  };
}
