import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
import type { CurrencyCode, MinorAmount } from "@ai-finance/shared-contracts";

/**
 * Merges Tailwind CSS class names while resolving utility conflicts safely.
 */
export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

const MINOR_UNITS_FACTOR = 100n;

const currencyFormatters = new Map<CurrencyCode, Intl.NumberFormat>();

function getCurrencyFormatter(currency: CurrencyCode): Intl.NumberFormat {
  let formatter = currencyFormatters.get(currency);
  if (!formatter) {
    formatter = new Intl.NumberFormat("tr-TR", {
      style: "currency",
      currency,
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    });
    currencyFormatters.set(currency, formatter);
  }
  return formatter;
}

/**
 * Formats an integer minor-unit monetary value (e.g. kurus for TRY, cents for
 * USD/EUR/GBP) using Turkish locale conventions without floating-point drift.
 */
export function formatMinorCurrency(
  amountMinor: MinorAmount,
  currency: CurrencyCode = "TRY",
): string {
  if (!Number.isSafeInteger(amountMinor)) {
    throw new RangeError("amountMinor must be a safe integer representing minor currency units.");
  }

  const normalized = amountMinor === 0 ? 0 : amountMinor;
  const raw = BigInt(normalized);
  const isNegative = raw < 0n;
  const abs = isNegative ? -raw : raw;
  const major = abs / MINOR_UNITS_FACTOR;
  const minor = abs % MINOR_UNITS_FACTOR;
  const decimalString = `${isNegative ? "-" : ""}${major.toString()}.${minor
    .toString()
    .padStart(2, "0")}`;

  return getCurrencyFormatter(currency).format(decimalString as Intl.StringNumericLiteral);
}
