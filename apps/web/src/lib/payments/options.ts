import type { Schemas } from "../api";
import type { FormState } from "../form";
import { readId } from "../leases/options";
import { names, oneOf, type Query, readPage } from "../options";
import { datesOf, PERIODS } from "../period";

export const PAYMENT_METHODS = names<Schemas["PaymentMethod"]>({
  CASH: true,
  BANK_TRANSFER: true,
  MONEY_TRANSFER: true,
  CHEQUE: true,
});
export const TIMES = ["all", ...PERIODS] as const;

export type PaymentFilters = {
  period: (typeof TIMES)[number];
  leaseId?: string;
  tenantId?: string;
  page: number;
};

/** What isn't valid is left out. */
export function readPaymentFilters(query: Query): PaymentFilters {
  return {
    period: oneOf(TIMES, query.period) ?? "all",
    leaseId: readId(query.leaseId),
    tenantId: readId(query.tenantId),
    page: readPage(query),
  };
}

/** The filters in use, without the page number. */
export function chosenPayments({
  period,
  leaseId,
  tenantId,
}: Omit<PaymentFilters, "page">): Record<string, string> {
  return {
    ...(period !== "all" && { period }),
    ...(leaseId && { leaseId }),
    ...(tenantId && { tenantId }),
  };
}

export function toPaymentQuery({ period, leaseId, tenantId, page }: PaymentFilters, today: string) {
  const dates = period === "all" ? null : datesOf(period, today);
  return { leaseId, tenantId, page, receivedFrom: dates?.from, receivedTo: dates?.to };
}

/** One row of what a payment pays, ready to be shown. */
export type PaidPeriod = {
  start: string;
  end: string;
  paid: string;
  /** The same in the currency of the payment, if that is another one. */
  converted?: string;
  stillOwed?: string;
};

/** What a payment would do, shown before it is recorded. */
export type PaymentCheck = {
  facts: [label: string, value: string][];
  periods: PaidPeriod[];
  credit?: string;
};

export type PaymentState = FormState & { check?: PaymentCheck };
