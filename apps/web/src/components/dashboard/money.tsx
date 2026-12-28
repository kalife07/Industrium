import { useLocale } from "next-intl";

import type { Schemas } from "@/lib/api";
import { formatMoney } from "@/lib/format";

/** Isolated, so an amount keeps its order inside Arabic text. */
export function Money({ amount, currency }: { amount: string; currency: Schemas["Currency"] }) {
  return <bdi className="whitespace-nowrap">{formatMoney(amount, currency, useLocale())}</bdi>;
}
