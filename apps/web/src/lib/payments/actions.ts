"use server";

import { refresh } from "next/cache";
import { RedirectType } from "next/navigation";
import { getLocale, getTranslations } from "next-intl/server";

import { redirect } from "@/i18n/navigation";
import { routing } from "@/i18n/routing";

import { ApiError, apiPost, type Schemas } from "../api";
import { isDate } from "../dates";
import { toAmountText, toRateText } from "../digits";
import { type FormState, read } from "../form";
import { formatDate, formatMoney, formatRate } from "../format";
import { CURRENCIES, readId } from "../leases/options";
import { oneOf } from "../options";
import { askAboutRate } from "../rates";
import { PAYMENT_METHODS, type PaymentCheck, type PaymentState } from "./options";

const NAMES = [
  "amount",
  "currency",
  "exchangeRate",
  "method",
  "receivedOn",
  "reference",
  "rentChargeId",
  "receiptLocale",
  "confirm",
] as const;
type Values = Record<(typeof NAMES)[number], string>;

/** First shows what the payment would pay, then records it. `key` stays the same however often it
 * is sent, so a lost answer or a double click never records it twice. */
export async function recordPayment(
  leaseId: string,
  rentCurrency: Schemas["Currency"],
  key: string,
  previous: PaymentState,
  form: FormData,
): Promise<PaymentState> {
  const values = Object.fromEntries(NAMES.map((name) => [name, read(form, name).trim()])) as Values;
  const step = read(form, "step");
  if (step === "change") return { values };

  const { payment, fields } = await readPayment(leaseId, rentCurrency, values);
  if (!payment) return { fields, values };
  let saved: Schemas["PaymentOut"];
  try {
    if (step !== "record") {
      const plan = await apiPost("/api/v1/payments/preview", payment);
      return { values, check: await describe(payment, plan) };
    }
    saved = await apiPost("/api/v1/payments", payment, { idempotencyKey: key });
  } catch (error) {
    if (step === "record" && error instanceof ApiError && error.code === "API_UNAVAILABLE") {
      // It may have been recorded. Another preview would then show the rent after that one.
      const t = await getTranslations("payments.problems");
      return { values, check: previous.check, message: t("noAnswer") };
    }
    return { ...(await explain(error)), values };
  }
  // Going back must not lead to the form that was just used.
  const href = `/payments/${saved.id}`;
  return redirect({ href, locale: await getLocale() }, RedirectType.replace);
}

async function readPayment(
  leaseId: string,
  rentCurrency: Schemas["Currency"],
  values: Values,
): Promise<{ payment?: Schemas["PaymentCreate"]; fields?: Record<string, string> }> {
  const t = await getTranslations("form");
  const amount = toAmountText(values.amount);
  const currency = oneOf(CURRENCIES, values.currency);
  const method = oneOf(PAYMENT_METHODS, values.method);
  // The field is filled in, but hidden, when it isn't needed.
  const needsRate = rentCurrency === "LBP" || currency === "LBP";
  const exchangeRate = needsRate ? toRateText(values.exchangeRate) : null;
  const fields: Record<string, string> = {};
  if (!amount) fields.amount = t(values.amount ? "numberInvalid" : "required");
  if (!currency) fields.currency = t("required");
  if (!method) fields.method = t("required");
  if (!isDate(values.receivedOn)) {
    fields.receivedOn = t(values.receivedOn ? "dateInvalid" : "required");
  }
  if (needsRate && !exchangeRate) {
    fields.exchangeRate = t(values.exchangeRate ? "numberInvalid" : "required");
  }
  if (!amount || !currency || !method || Object.keys(fields).length) return { fields };
  const rentChargeId = readId(values.rentChargeId);
  return {
    payment: {
      leaseId,
      amount,
      currency,
      method,
      receivedOn: values.receivedOn,
      exchangeRate,
      confirmRate: values.confirm === "on",
      reference: values.reference || null,
      rentChargeIds: rentChargeId ? [rentChargeId] : null,
      receiptLocale: oneOf(routing.locales, values.receiptLocale) ?? null,
    },
  };
}

async function describe(
  payment: Schemas["PaymentCreate"],
  { allocations, creditAmount }: Schemas["PaymentPreview"],
): Promise<PaymentCheck> {
  const locale = await getLocale();
  const t = await getTranslations("payments.fields");
  const methods = await getTranslations("paymentMethod");
  const { amount, currency, exchangeRate, method, receivedOn, reference } = payment;
  const money = (value: string) => formatMoney(value, currency, locale);
  return {
    facts: [
      [t("amount"), money(amount)],
      [t("method"), methods(method)],
      [t("receivedOn"), formatDate(receivedOn)],
      [t("exchangeRate"), exchangeRate ? formatRate(exchangeRate, locale) : ""],
      [t("reference"), reference ?? ""],
    ],
    periods: allocations.map((one) => ({
      start: formatDate(one.periodStart),
      end: formatDate(one.periodEnd),
      paid: formatMoney(one.amountInChargeCurrency, one.chargeCurrency, locale),
      converted: one.chargeCurrency === currency ? undefined : money(one.amountInPaymentCurrency),
      stillOwed: formatMoney(one.stillOwed, one.chargeCurrency, locale),
    })),
    credit: /[1-9]/.test(creditAmount) ? money(creditAmount) : undefined,
  };
}

/** Pays rent of the chosen lease with what is left of this payment. */
export async function applyCredit(id: string, _: FormState, form: FormData): Promise<FormState> {
  const t = await getTranslations("form");
  const values = {
    leaseId: read(form, "leaseId"),
    exchangeRate: read(form, "exchangeRate").trim(),
    confirm: read(form, "confirm"),
  };
  const leaseId = readId(values.leaseId);
  const exchangeRate = toRateText(values.exchangeRate);
  const fields: Record<string, string> = {};
  if (!leaseId) fields.leaseId = t("required");
  if (values.exchangeRate && !exchangeRate) fields.exchangeRate = t("numberInvalid");
  if (Object.keys(fields).length) return { fields, values };
  try {
    await apiPost(
      "/api/v1/payments/{payment_id}/allocations",
      { leaseId, exchangeRate, confirmRate: values.confirm === "on" },
      { values: { payment_id: id } },
    );
  } catch (error) {
    if (error instanceof ApiError && error.code === "CHARGE_NOT_PAYABLE") {
      const problems = await getTranslations("payments.problems");
      return { fields: { leaseId: problems("nothingOwed") }, values };
    }
    return { ...(await explain(error)), values };
  }
  refresh();
  return {};
}

export async function voidPayment(id: string, _: FormState, form: FormData): Promise<FormState> {
  const t = await getTranslations("form");
  const values = { reason: read(form, "reason").trim() };
  if (!values.reason) return { fields: { reason: t("required") }, values };
  try {
    await apiPost("/api/v1/payments/{payment_id}/void", values, { values: { payment_id: id } });
  } catch (error) {
    return { ...(await explain(error)), values };
  }
  refresh();
  return {};
}

async function explain(error: unknown): Promise<FormState> {
  if (!(error instanceof ApiError)) throw error;
  const form = await getTranslations("form");
  const t = await getTranslations("payments.problems");
  const FIELD_PROBLEMS: Record<string, string> = {
    LBP_WITH_DECIMALS: t("lbpDecimals"),
    IN_FUTURE: t("inFuture"),
    ALREADY_SET: t("rateAlreadySet"),
  };
  switch (error.code) {
    case "VALIDATION_ERROR":
      return {
        fields: Object.fromEntries(
          error.fields.map(({ field, code }) => [field, FIELD_PROBLEMS[code] ?? form("invalid")]),
        ),
      };
    case "RATE_CONFIRMATION_REQUIRED":
      return askAboutRate(error);
    case "EXCHANGE_RATE_REQUIRED":
      return { fields: { exchangeRate: t("rateNeeded") } };
    case "CHARGE_NOT_PAYABLE":
      return { fields: { rentChargeId: t("alreadyPaid") } };
    case "IDEMPOTENCY_KEY_REUSED":
      return { message: t("formUsed") };
    case "NO_CREDIT_LEFT":
    case "PAYMENT_VOIDED":
    case "LEASE_NOT_PAYABLE":
    case "NOT_FOUND":
      return { message: t("changed") };
    default:
      return { message: form("tryLater") };
  }
}
