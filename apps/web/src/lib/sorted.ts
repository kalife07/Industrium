import type { Locale } from "next-intl";

/** Options in the alphabetical order of the page's language. */
export function sortedByLabel<T extends string>(
  values: readonly T[],
  label: (value: T) => string,
  locale: Locale,
): { value: T; label: string }[] {
  const { compare } = new Intl.Collator(locale);
  return values
    .map((value) => ({ value, label: label(value) }))
    .sort((a, b) => compare(a.label, b.label));
}
