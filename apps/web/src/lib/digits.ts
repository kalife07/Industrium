/** "٠١٢" and "۰۱۲" → "012". Arabic keyboards type these. */
export function westernDigits(text: string): string {
  return text.replace(/[٠-٩۰-۹]/g, (digit) => String(digit.charCodeAt(0) & 0xf));
}

/** An amount of money, also with thousands separators: "45,000,000" and "1.200,50". Null if it isn't
 * one. Money never has three decimals, so "1,200" can only be twelve hundred. */
export function toAmountText(input: string): string | null {
  const text = westernDigits(input).replace(/\s/g, "").replace(/٬/g, ",").replace(/٫/g, ".");
  const grouped = /^([1-9]\d{0,2}(?:([,.])\d{3})(?:\2\d{3})*)(?:(?!\2)[,.](\d{1,2}))?$/.exec(text);
  if (!grouped) return toDecimalText(text);
  const [, whole = "", , decimals] = grouped;
  return whole.replace(/[,.]/g, "") + (decimals ? `.${decimals}` : "");
}

/** "140,5" → "140.5". Null if it isn't a plain number, or could be read in two ways ("1,200"). */
export function toDecimalText(input: string): string | null {
  const text = westernDigits(input).replace(/\s/g, "").replace(/[,٫]/, ".");
  return /^\d+(\.\d{1,2})?$/.test(text) ? text : null;
}

/** An exchange rate: like an amount, or with up to four decimals. */
export function toRateText(input: string): string | null {
  const text = westernDigits(input).replace(/\s/g, "").replace(/٫/g, ".");
  return toAmountText(input) ?? (/^\d+\.\d{1,4}$/.test(text) ? text : null);
}

/** "45000000.00" → "45000000" and "89500.5000" → "89500.50", which are easier to change. */
export function withoutZeros(number: string): string {
  return number.replace(/\.0+$/, "").replace(/(\.\d{2,}?)0+$/, "$1");
}
