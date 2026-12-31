import type { Schemas } from "../api";
import { toAmountText } from "../digits";
import { CURRENCIES } from "../leases/options";
import { oneOf, type Query, readPage, readWords } from "../options";

/** The parts of a property's page, and the bills in each. */
export const SECTIONS = {
  utilities: ["water", "electricity"],
  tax: ["tax"],
  maintenance: ["maintenance"],
} as const;
export type Section = keyof typeof SECTIONS;
export type BillName = (typeof SECTIONS)[Section][number];
export const BILLS: readonly BillName[] = Object.values(SECTIONS).flat();

export type UtilityFilters = { q?: string; page: number };

export function readUtilityFilters(query: Query): UtilityFilters {
  return { q: readWords(query), page: readPage(query) };
}

/** Reads the bills of one section from what was typed. "No bill" is `null`, which removes the old
 * amount. A problem is the name of a text under "form". */
export function readBills(section: Section, values: Record<string, string>) {
  const bills: Schemas["UtilityUpdate"] = {};
  const problems: Record<string, "required" | "numberInvalid"> = {};
  for (const name of SECTIONS[section]) {
    const typed = values[`${name}Amount`] ?? "";
    // Water and electricity have a box to tick. For the others, an empty amount says it.
    const hasBill = section === "utilities" ? values[name] === "on" : typed !== "";
    if (!hasBill) {
      bills[name] = null;
      continue;
    }
    const amount = toAmountText(typed);
    const currency = oneOf(CURRENCIES, values[`${name}Currency`]);
    if (!amount) problems[`${name}Amount`] = typed ? "numberInvalid" : "required";
    if (!currency) problems[`${name}Currency`] = "required";
    if (amount && currency) bills[name] = { amount, currency };
  }
  return { bills, problems };
}
