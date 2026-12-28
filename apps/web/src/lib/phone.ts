import { westernDigits } from "./digits";

const LEBANON = "+961";

/** "03/123 456" → "+9613123456". Numbers without a country code are Lebanese. Null if invalid. */
export function toE164(input: string): string | null {
  const compact = westernDigits(input).replace(/[\s()./-]/g, "");
  const international = compact.startsWith("00")
    ? `+${compact.slice(2)}`
    : compact.startsWith("+")
      ? compact
      : LEBANON + compact.replace(/^0/, "");
  return /^\+[1-9][0-9]{6,14}$/.test(international) ? international : null;
}
