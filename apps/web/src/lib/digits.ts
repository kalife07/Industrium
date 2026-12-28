/** "٠١٢" and "۰۱۲" → "012". Arabic keyboards type these. */
export function westernDigits(text: string): string {
  return text.replace(/[٠-٩۰-۹]/g, (digit) => String(digit.charCodeAt(0) & 0xf));
}

/** "140,5" → "140.5". Null if it isn't a plain number, or could be read in two ways ("1,200"). */
export function toDecimalText(input: string): string | null {
  const text = westernDigits(input).replace(/\s/g, "").replace(/[,٫]/, ".");
  return /^\d+(\.\d{1,2})?$/.test(text) ? text : null;
}
