import type { Schemas } from "./api";
import type { Locale } from "@/i18n/routing";

type Currency = Schemas["Currency"];

// Western digits everywhere. Arabic uses 1,300.00 as in English: ar-LB would write 1.300,00,
// which is easy to misread next to the other format. Month names stay Lebanese.
const NUMBERS: Record<Locale, string> = { ar: "ar-AE", fr: "fr", en: "en" };
const DATES: Record<Locale, string> = { ar: "ar-LB", fr: "fr", en: "en" };

/** Formats the API's exact text. It never becomes a JS number, so no digit can change. */
function exact(format: Intl.NumberFormat, amount: string): string {
  return format.format(amount as Intl.StringNumericLiteral);
}

/** USD with two decimals, LBP with none. Show it inside <bdi>. */
export function formatMoney(amount: string, currency: Currency, locale: Locale): string {
  const digits = currency === "USD" ? 2 : 0;
  const number = exact(
    new Intl.NumberFormat(NUMBERS[locale], {
      numberingSystem: "latn",
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    }),
    amount,
  );
  if (currency === "USD") return locale === "fr" ? `${number} $` : `$${number}`;
  return locale === "ar" ? `${number} ل.ل.` : `${number} LBP`;
}

/** LBP per 1 USD, without the decimals when they are zero. */
export function formatRate(rate: string, locale: Locale): string {
  return exact(
    new Intl.NumberFormat(NUMBERS[locale], { numberingSystem: "latn", maximumFractionDigits: 4 }),
    rate,
  );
}

/** "140.50" → "140.5 m²". */
export function formatArea(area: string, locale: Locale): string {
  const number = exact(
    new Intl.NumberFormat(NUMBERS[locale], { numberingSystem: "latn", maximumFractionDigits: 2 }),
    area,
  );
  return `${number} ${locale === "ar" ? "م²" : "m²"}`;
}

export function formatPercent(share: string, locale: Locale): string {
  const percent = new Intl.NumberFormat(NUMBERS[locale], {
    numberingSystem: "latn",
    style: "percent",
  });
  return exact(percent, share);
}

/** "2026-12-01" → "01/12/2026". A plain date, so no time zone is involved. */
export function formatDate(date: string): string {
  return date.split("-").reverse().join("/");
}

/** "2026-12" → "December 2026". */
export function formatMonth(month: string, locale: Locale): string {
  return new Intl.DateTimeFormat(DATES[locale], {
    numberingSystem: "latn",
    timeZone: "UTC",
    month: "long",
    year: "numeric",
  }).format(new Date(`${month}-01T00:00:00Z`));
}

/** Short numbers for a chart axis: 10K, 45M. */
export function formatCompact(value: number, locale: Locale): string {
  return new Intl.NumberFormat(NUMBERS[locale], {
    numberingSystem: "latn",
    notation: "compact",
  }).format(value);
}
