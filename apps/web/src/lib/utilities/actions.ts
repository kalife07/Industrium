"use server";

import { refresh } from "next/cache";
import { getLocale, getTranslations } from "next-intl/server";

import { redirect } from "@/i18n/navigation";

import { apiDelete, ApiError, apiPatch, apiPost, type Schemas } from "../api";
import { type FormState, read } from "../form";
import { readBills, type Section, SECTIONS } from "./options";

/** Saves the amounts of one section. The others stay as they are. */
export async function saveBills(
  id: string,
  section: Section,
  _: FormState,
  form: FormData,
): Promise<FormState> {
  const names = SECTIONS[section].flatMap((name) => [name, `${name}Amount`, `${name}Currency`]);
  const values = Object.fromEntries(names.map((name) => [name, read(form, name).trim()]));
  const { bills, problems } = readBills(section, values);
  if (Object.keys(problems).length) {
    const t = await getTranslations("form");
    const fields = Object.entries(problems).map(([field, problem]) => [field, t(problem)]);
    return { fields: Object.fromEntries(fields) as Record<string, string>, values };
  }
  return change(id, bills, values);
}

export async function renameUtility(id: string, _: FormState, form: FormData): Promise<FormState> {
  const name = read(form, "name").trim();
  if (!name) return missingName();
  return change(id, { name }, { name });
}

/** A place that isn't one of the properties. */
export async function addUtility(_: FormState, form: FormData): Promise<FormState> {
  const name = read(form, "name").trim();
  if (!name) return missingName();
  let added: Schemas["UtilityOut"];
  try {
    added = await apiPost("/api/v1/utilities", { name });
  } catch (error) {
    return { ...(await explain(error)), values: { name } };
  }
  return redirect({ href: `/utilities/${added.id}`, locale: await getLocale() });
}

export async function deleteUtility(id: string): Promise<FormState> {
  try {
    await apiDelete("/api/v1/utilities/{utility_id}", { utility_id: id });
  } catch (error) {
    // Already deleted, for example by a double click: the list is the right place.
    if (!(error instanceof ApiError && error.code === "NOT_FOUND")) return explain(error);
  }
  return redirect({ href: "/utilities", locale: await getLocale() });
}

async function change(
  id: string,
  data: Schemas["UtilityUpdate"],
  values: Record<string, string>,
): Promise<FormState> {
  try {
    await apiPatch("/api/v1/utilities/{utility_id}", { utility_id: id }, data);
  } catch (error) {
    return { ...(await explain(error)), values };
  }
  refresh();
  return { saved: (await getTranslations("utilities"))("saved") };
}

async function missingName(): Promise<FormState> {
  const t = await getTranslations("form");
  return { fields: { name: t("required") }, values: { name: "" } };
}

async function explain(error: unknown): Promise<FormState> {
  if (!(error instanceof ApiError)) throw error;
  const form = await getTranslations("form");
  const t = await getTranslations("utilities");
  if (error.code === "NOT_FOUND") return { message: t("gone") };
  if (error.code !== "VALIDATION_ERROR") return { message: form("tryLater") };
  return {
    fields: Object.fromEntries(
      error.fields.map(({ field, code }) => {
        const [name = "", part] = field.split(".");
        if (part !== "amount") return [name, form("invalid")];
        const problem = code === "LBP_WITH_DECIMALS" ? "lbpDecimals" : "amountInvalid";
        return [`${name}Amount`, t(`problems.${problem}`)];
      }),
    ),
  };
}
