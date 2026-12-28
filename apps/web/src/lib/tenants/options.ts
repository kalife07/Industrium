import type { Locale } from "next-intl";

import type { Schemas } from "../api";
import { names, type Query, readPage, readWords } from "../options";
import { sortedByLabel } from "../sorted";

export const ID_TYPES = names<Schemas["IdDocumentType"]>({ ID_CARD: true, PASSPORT: true });

/** ISO 3166-1. The names come from the language data built into Node.js. */
export const COUNTRIES = (
  "AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR " +
  "BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ " +
  "EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW " +
  "GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY " +
  "KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV " +
  "MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY " +
  "QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG " +
  "TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW"
).split(" ");

export function countryName(code: string, locale: Locale): string {
  return new Intl.DisplayNames([locale], { type: "region" }).of(code) ?? code;
}

/** In alphabetical order, with Lebanon first. */
export function countryOptions(locale: Locale): { value: string; label: string }[] {
  const others = COUNTRIES.filter((code) => code !== "LB");
  const label = (code: string) => countryName(code, locale);
  return [{ value: "LB", label: label("LB") }, ...sortedByLabel(others, label, locale)];
}

export type TenantFilters = { q?: string; archived: boolean; page: number };

export function readTenantFilters(query: Query): TenantFilters {
  return { q: readWords(query), archived: query.archived === "true", page: readPage(query) };
}

/** The filters in use, without the page number. */
export function chosenTenants({ q, archived }: TenantFilters): Record<string, string> {
  return { ...(q && { q }), ...(archived && { archived: "true" }) };
}
