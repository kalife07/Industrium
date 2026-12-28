"use server";

import { refresh } from "next/cache";
import { getLocale, getTranslations } from "next-intl/server";

import { redirect } from "@/i18n/navigation";

import { ApiError, apiPatch, apiPost, type Schemas } from "../api";
import { isDate } from "../dates";
import { toAmountText } from "../digits";
import { type FormState, read } from "../form";
import { formatDate } from "../format";
import { oneOf } from "../options";
import {
  CONTRACT_CHOICES,
  CONTRACT_LANGUAGES,
  CURRENCIES,
  FREQUENCIES,
  type LeaseFieldName,
  readId,
} from "./options";

const SEASONAL = ["no", "yes"] as const;
const TERMS: LeaseFieldName[] = [
  "startDate",
  "endDate",
  "signedOn",
  "rentAmount",
  "currency",
  "paymentFrequency",
  "finalPeriodAmount",
];

/** Reads the dates and the rent, which a new lease and a renewal have in common. */
async function readTerms(form: FormData, names: LeaseFieldName[]) {
  const t = await getTranslations("form");
  const values = Object.fromEntries(names.map((name) => [name, read(form, name).trim()]));
  const fields: Record<string, string> = {};
  const value = (name: LeaseFieldName) => values[name] ?? "";
  function required<T>(name: LeaseFieldName, result: T | null | undefined, problem: string): T {
    if (!result) fields[name] = value(name) ? problem : t("required");
    return result as T; // not used when a field is wrong
  }
  const date = (name: LeaseFieldName) => (isDate(value(name)) ? value(name) : null);
  const terms = {
    startDate: required("startDate", date("startDate"), t("dateInvalid")),
    endDate: required("endDate", date("endDate"), t("dateInvalid")),
    signedOn: date("signedOn"),
    rentAmount: required("rentAmount", toAmountText(value("rentAmount")), t("numberInvalid")),
    currency: required("currency", oneOf(CURRENCIES, value("currency")), t("required")),
    paymentFrequency: required(
      "paymentFrequency",
      oneOf(FREQUENCIES, value("paymentFrequency")),
      t("required"),
    ),
    finalPeriodAmount: toAmountText(value("finalPeriodAmount")),
  };
  if (value("signedOn") && !terms.signedOn) fields.signedOn = t("dateInvalid");
  if (value("finalPeriodAmount") && !terms.finalPeriodAmount) {
    fields.finalPeriodAmount = t("numberInvalid");
  }
  return { terms, values, fields, required };
}

/** Saves a new draft, or changes the one with this ID. A renewal keeps its property and tenant. */
export async function saveLease(
  id: string | null,
  isRenewal: boolean,
  _: FormState,
  form: FormData,
): Promise<FormState> {
  const t = await getTranslations("form");
  const links: LeaseFieldName[] = isRenewal ? [] : ["propertyId", "tenantId"];
  const { terms, values, fields, required } = await readTerms(form, [
    ...links,
    "isSeasonal",
    ...TERMS,
  ]);
  const seasonal = required("isSeasonal", oneOf(SEASONAL, values.isSeasonal), t("required"));
  const data = { ...terms, isSeasonal: seasonal === "yes" };
  const parties = isRenewal
    ? null
    : {
        propertyId: required("propertyId", readId(values.propertyId), t("required")),
        tenantId: required("tenantId", readId(values.tenantId), t("required")),
      };
  if (Object.keys(fields).length) return { fields, values };

  let saved: Schemas["LeaseOut"];
  try {
    if (id) {
      const body = { ...data, ...parties };
      saved = await apiPatch("/api/v1/leases/{lease_id}", { lease_id: id }, body);
    } else if (parties) {
      saved = await apiPost("/api/v1/leases", { ...data, ...parties });
    } else {
      throw new Error("A new renewal is made by renewLease");
    }
  } catch (error) {
    return { ...(await explain(error)), values };
  }
  return redirect({ href: `/leases/${saved.id}`, locale: await getLocale() });
}

export async function renewLease(id: string, _: FormState, form: FormData): Promise<FormState> {
  const { terms, values, fields } = await readTerms(form, TERMS);
  if (Object.keys(fields).length) return { fields, values };
  let draft: Schemas["LeaseOut"];
  try {
    draft = await apiPost("/api/v1/leases/{lease_id}/renew", terms, { values: { lease_id: id } });
  } catch (error) {
    return { ...(await explain(error)), values };
  }
  return redirect({ href: `/leases/${draft.id}`, locale: await getLocale() });
}

export async function createContract(id: string, _: FormState, form: FormData): Promise<FormState> {
  const t = await getTranslations("form");
  const values = { languages: read(form, "languages") };
  const choice = oneOf(CONTRACT_CHOICES, values.languages);
  if (!choice) return { fields: { languages: t("required") }, values };
  return act(values, () =>
    apiPost("/api/v1/leases/{lease_id}/contract", CONTRACT_LANGUAGES[choice], {
      values: { lease_id: id },
      seconds: 60, // a browser is started to draw it
    }),
  );
}

export async function activateLease(id: string, _: FormState, form: FormData): Promise<FormState> {
  const t = await getTranslations("form");
  const values = { signedOn: read(form, "signedOn"), chargesFrom: read(form, "chargesFrom") };
  const fields: Record<string, string> = {};
  if (!isDate(values.signedOn)) {
    fields.signedOn = t(values.signedOn ? "dateInvalid" : "required");
  }
  if (values.chargesFrom && !isDate(values.chargesFrom)) fields.chargesFrom = t("dateInvalid");
  if (Object.keys(fields).length) return { fields, values };
  return act(values, () =>
    apiPost(
      "/api/v1/leases/{lease_id}/activate",
      { signedOn: values.signedOn, chargesFrom: values.chargesFrom || null },
      { values: { lease_id: id } },
    ),
  );
}

export async function endLease(id: string, _: FormState, form: FormData): Promise<FormState> {
  const values = { confirmProtectedPeriod: read(form, "confirmProtectedPeriod") };
  return act(values, () =>
    apiPost(
      "/api/v1/leases/{lease_id}/end",
      { confirmProtectedPeriod: values.confirmProtectedPeriod === "on" },
      { values: { lease_id: id } },
    ),
  );
}

export async function terminateLease(id: string, _: FormState, form: FormData): Promise<FormState> {
  const t = await getTranslations("form");
  const values = {
    terminatedOn: read(form, "terminatedOn"),
    reason: read(form, "reason").trim(),
    confirmProtectedPeriod: read(form, "confirmProtectedPeriod"),
  };
  const fields: Record<string, string> = {};
  if (!isDate(values.terminatedOn)) {
    fields.terminatedOn = t(values.terminatedOn ? "dateInvalid" : "required");
  }
  if (!values.reason) fields.reason = t("required");
  if (Object.keys(fields).length) return { fields, values };
  return act(values, () =>
    apiPost(
      "/api/v1/leases/{lease_id}/terminate",
      { ...values, confirmProtectedPeriod: values.confirmProtectedPeriod === "on" },
      { values: { lease_id: id } },
    ),
  );
}

export async function cancelLease(id: string, _: FormState, form: FormData): Promise<FormState> {
  const t = await getTranslations("form");
  const values = { reason: read(form, "reason").trim() };
  if (!values.reason) return { fields: { reason: t("required") }, values };
  return act(values, () =>
    apiPost("/api/v1/leases/{lease_id}/cancel", values, { values: { lease_id: id } }),
  );
}

/** Stays on the page of the lease, which then shows its new state. */
async function act(
  values: Record<string, string>,
  request: () => Promise<unknown>,
): Promise<FormState> {
  try {
    await request();
  } catch (error) {
    return { ...(await explain(error)), values };
  }
  refresh();
  return {};
}

async function explain(error: unknown): Promise<FormState> {
  if (!(error instanceof ApiError)) throw error;
  const form = await getTranslations("form");
  const t = await getTranslations("leases.problems");
  const problem = (code: string) => {
    switch (code) {
      case "BEFORE_START":
        return t("endBeforeStart");
      case "BEFORE_PREVIOUS_END":
        return t("beforePrevious");
      case "LBP_WITH_DECIMALS":
        return t("lbpDecimals");
      case "IN_FUTURE":
        return t("inFuture");
      default:
        return form("invalid");
    }
  };
  switch (error.code) {
    case "VALIDATION_ERROR":
      return {
        fields: Object.fromEntries(
          error.fields.map(({ field, code }) => [
            field,
            field === "terminatedOn" && code === "BEFORE_START" ? t("beforeStart") : problem(code),
          ]),
        ),
      };
    case "FINAL_PERIOD_AMOUNT_REQUIRED": {
      const [start, end] = [error.detail("periodStart"), error.detail("periodEnd")];
      return {
        fields: {
          finalPeriodAmount: t("finalRequired", { start: formatDate(start), end: formatDate(end) }),
        },
      };
    }
    case "FINAL_PERIOD_AMOUNT_NOT_ALLOWED":
      return { fields: { finalPeriodAmount: t("finalNotAllowed") } };
    case "PROTECTED_PERIOD_CONFIRMATION_REQUIRED":
      return { fields: { confirmProtectedPeriod: t("confirm") } };
    case "OLD_RENT_NOT_SUPPORTED":
      return { message: t("oldRent") };
    case "LEASE_DATES_OVERLAP":
      return { message: t("overlap") };
    case "PROPERTY_STILL_OCCUPIED":
      return { message: t("occupied") };
    case "TENANT_ARCHIVED":
      return { message: t("tenantArchived") };
    case "LEASE_NOT_RENEWABLE":
      return { message: t("notRenewable") };
    case "LEASE_ALREADY_RENEWED":
      return { message: t("alreadyRenewed") };
    case "LEASE_NOT_YET_ENDED":
      return { message: t("notYetEnded") };
    case "LEASE_PAST_END":
      return { message: t("pastEnd") };
    case "LEASE_HAS_PAYMENTS":
      return { message: t("payments") };
    case "PDF_UNAVAILABLE":
      return { message: (await getTranslations("leases.contract"))("unavailable") };
    case "LEASE_NOT_DRAFT":
    case "LEASE_NOT_ACTIVE":
    case "LEASE_NOT_CANCELLABLE":
      return { message: t("changed") };
    case "NOT_FOUND":
      return { message: t("gone") };
    default:
      return { message: form("tryLater") };
  }
}
