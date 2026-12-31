"use server";

import { refresh } from "next/cache";
import { getLocale, getTranslations } from "next-intl/server";

import { redirect } from "@/i18n/navigation";

import { ApiError, apiGet, apiPatch, apiPost, type Schemas } from "../api";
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
  "notes",
];

/** Reads the dates, the rent and the notes, which a new lease and a renewal have in common. */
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
    notes: value("notes") || null,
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

/** The landlord's own notes, which can be changed whatever the state of the lease. */
export async function saveLeaseNotes(id: string, _: FormState, form: FormData): Promise<FormState> {
  const values = { notes: read(form, "notes").trim() };
  try {
    await apiPatch("/api/v1/leases/{lease_id}", { lease_id: id }, { notes: values.notes || null });
  } catch (error) {
    return { ...(await explain(error)), values };
  }
  refresh();
  return { saved: (await getTranslations("leases.notes"))("saved"), values };
}

/** The API replaces the whole list, so the ones already there are sent again. */
async function changeCustomRents(
  id: string,
  change: (rents: Schemas["CustomRentOut"][]) => Schemas["CustomRentOut"][],
) {
  const path = { lease_id: id };
  const { customRents } = await apiGet("/api/v1/leases/{lease_id}", { values: path });
  await apiPatch("/api/v1/leases/{lease_id}", path, { customRents: change(customRents) });
}

export async function addCustomRent(id: string, _: FormState, form: FormData): Promise<FormState> {
  const t = await getTranslations("form");
  const problems = await getTranslations("leases.problems");
  const [startDate, endDate] = [read(form, "rentFrom"), read(form, "rentUntil")];
  const values = {
    rentFrom: startDate,
    rentUntil: endDate,
    customAmount: read(form, "customAmount"),
  };
  const amount = toAmountText(values.customAmount);
  const fields: Record<string, string> = {};
  if (!isDate(startDate)) fields.rentFrom = t(startDate ? "dateInvalid" : "required");
  if (!isDate(endDate)) fields.rentUntil = t(endDate ? "dateInvalid" : "required");
  else if (endDate < startDate) fields.rentUntil = problems("rentUntilBeforeFrom");
  if (!amount) fields.customAmount = t(values.customAmount.trim() ? "numberInvalid" : "required");
  if (!amount || Object.keys(fields).length) return { fields, values };
  try {
    await changeCustomRents(id, (rents) => [...rents, { startDate, endDate, amount }]);
  } catch (error) {
    if (!(error instanceof ApiError)) throw error;
    const code = error.fields.find(({ field }) => field === "customRents")?.code;
    if (code === "NOT_WHOLE_PERIODS") {
      const isStart = error.detail("part") === "startDate";
      const message = problems(isStart ? "notPeriodStart" : "notPeriodEnd", {
        dates: await nearestDays(error),
      });
      return { fields: { [isStart ? "rentFrom" : "rentUntil"]: message }, values };
    }
    if (code === "OVERLAP") return { fields: { rentUntil: problems("rentsOverlap") }, values };
    if (code === "LBP_WITH_DECIMALS") {
      return { fields: { customAmount: problems("lbpDecimals") }, values };
    }
    return { ...(await explain(error)), values };
  }
  refresh();
  return {};
}

/** "01/07/2026 or 01/08/2026", from the API's answer to a day that fits no payment period. */
async function nearestDays(error: ApiError): Promise<string> {
  const days = error.list("nearest").map((day) => `\u2068${formatDate(day)}\u2069`);
  return new Intl.ListFormat(await getLocale(), { type: "disjunction" }).format(days);
}

/** For an active lease, once the tenant has agreed. */
export async function changeRent(id: string, _: FormState, form: FormData): Promise<FormState> {
  const t = await getTranslations("form");
  const names = ["startDate", "endDate", "amount", "agreedOn", "note"] as const;
  const values = Object.fromEntries(names.map((name) => [name, read(form, name).trim()])) as Record<
    (typeof names)[number],
    string
  >;
  const fields: Record<string, string> = {};
  for (const name of ["startDate", "endDate", "agreedOn"] as const) {
    if (values[name] ? !isDate(values[name]) : name !== "endDate") {
      fields[name] = t(values[name] ? "dateInvalid" : "required");
    }
  }
  const amount = toAmountText(values.amount);
  if (!amount) fields.amount = t(values.amount ? "numberInvalid" : "required");
  if (!amount || Object.keys(fields).length) return { fields, values };
  const { startDate, endDate, agreedOn, note } = values;
  const body = { startDate, endDate: endDate || null, amount, agreedOn, note: note || null };
  return act(values, () =>
    apiPost("/api/v1/leases/{lease_id}/change-rent", body, { values: { lease_id: id } }),
  );
}

export async function removeCustomRent(id: string, startDate: string): Promise<FormState> {
  return act({}, () =>
    changeCustomRents(id, (rents) => rents.filter((rent) => rent.startDate !== startDate)),
  );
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
  const nearest = await nearestDays(error);
  const problem = (code: string, field: string) => {
    switch (code) {
      case "NOT_WHOLE_PERIODS":
        return t(field === "startDate" ? "notPeriodStart" : "notPeriodEnd", { dates: nearest });
      case "ALREADY_STARTED":
        return t("periodStarted");
      case "UNCHANGED":
        return t("rentUnchanged");
      case "BEFORE_SIGNATURE":
        return t("beforeSignature");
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
      if (error.fields.some(({ field }) => field === "customRents")) {
        return { message: t("rentsDontFit") };
      }
      return {
        fields: Object.fromEntries(
          error.fields.map(({ field, code }) => [
            field,
            field === "terminatedOn" && code === "BEFORE_START"
              ? t("beforeStart")
              : problem(code, field),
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
    case "RENT_ALREADY_PAID": {
      const date = `\u2068${formatDate(error.detail("periodStart"))}\u2069`;
      return { message: t("rentPaid", { date }) };
    }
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
