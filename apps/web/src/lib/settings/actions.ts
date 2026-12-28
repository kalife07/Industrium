"use server";

import { refresh } from "next/cache";
import { getTranslations } from "next-intl/server";

import { routing } from "@/i18n/routing";

import { ApiError, apiPatch, apiPost } from "../api";
import { isDate } from "../dates";
import { toRateText } from "../digits";
import { type FormState, read } from "../form";
import { oneOf } from "../options";
import { toE164 } from "../phone";
import { askAboutRate } from "../rates";

export async function saveOrganization(_: FormState, form: FormData): Promise<FormState> {
  const t = await getTranslations("form");
  const names = ["name", "nameAr", "phone", "address", "defaultLocale"] as const;
  const values = Object.fromEntries(names.map((name) => [name, read(form, name).trim()])) as Record<
    (typeof names)[number],
    string
  >;
  const phone = toE164(values.phone);
  const fields: Record<string, string> = {};
  if (!values.name) fields.name = t("required");
  if (values.phone && !phone) fields.phone = t("phoneInvalid");
  if (Object.keys(fields).length) return { fields, values };
  try {
    await apiPatch(
      "/api/v1/organizations/current",
      {},
      {
        name: values.name,
        nameAr: values.nameAr || null,
        phone,
        address: values.address || null,
        defaultLocale: oneOf(routing.locales, values.defaultLocale),
      },
    );
  } catch (error) {
    return { ...(await explain(error)), values };
  }
  refresh();
  return { saved: (await getTranslations("settings"))("saved") };
}

export async function setRate(_: FormState, form: FormData): Promise<FormState> {
  const t = await getTranslations("form");
  const values = {
    rate: read(form, "rate").trim(),
    effectiveDate: read(form, "effectiveDate"),
    confirm: read(form, "confirm"),
  };
  const rate = toRateText(values.rate);
  const fields: Record<string, string> = {};
  if (!rate) fields.rate = t(values.rate ? "numberInvalid" : "required");
  if (!isDate(values.effectiveDate)) {
    fields.effectiveDate = t(values.effectiveDate ? "dateInvalid" : "required");
  }
  if (!rate || Object.keys(fields).length) return { fields, values };
  try {
    await apiPost("/api/v1/exchange-rates", {
      rate,
      effectiveDate: values.effectiveDate,
      confirmRate: values.confirm === "on",
    });
  } catch (error) {
    return { ...(await explain(error)), values };
  }
  refresh();
  return { saved: (await getTranslations("settings"))("saved") };
}

async function explain(error: unknown): Promise<FormState> {
  if (!(error instanceof ApiError)) throw error;
  const t = await getTranslations("form");
  if (error.code === "RATE_CONFIRMATION_REQUIRED") return askAboutRate(error);
  if (error.code === "VALIDATION_ERROR") {
    return {
      fields: Object.fromEntries(error.fields.map(({ field }) => [field, t("invalid")])),
    };
  }
  return { message: t("tryLater") };
}
