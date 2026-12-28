"use server";

import { refresh } from "next/cache";
import { getLocale, getTranslations } from "next-intl/server";

import { redirect } from "@/i18n/navigation";

import { apiDelete, ApiError, apiPatch, apiPost, type Schemas } from "../api";
import { isEmail } from "../auth/form";
import { westernDigits } from "../digits";
import { type FormState, read } from "../form";
import { oneOf } from "../options";
import { toE164 } from "../phone";
import { COUNTRIES, ID_TYPES } from "./options";

const FIELDS = [
  "fullName",
  "fullNameAr",
  "phone",
  "email",
  "nationality",
  "idDocumentType",
  "idDocumentNumber",
  "emergencyContactName",
  "emergencyContactPhone",
] as const;

/** Adds a tenant, or changes the one with this ID. */
export async function saveTenant(
  id: string | null,
  _: FormState,
  form: FormData,
): Promise<FormState> {
  const t = await getTranslations("form");
  const values = Object.fromEntries(
    FIELDS.map((name) => [name, read(form, name).trim()]),
  ) as Record<(typeof FIELDS)[number], string>;
  const phone = toE164(values.phone);
  const emergencyPhone = toE164(values.emergencyContactPhone);
  const idType = oneOf(ID_TYPES, values.idDocumentType);
  const idNumber = westernDigits(values.idDocumentNumber);

  const fields: Record<string, string> = {};
  if (!values.fullName) fields.fullName = t("required");
  if (!phone) fields.phone = t(values.phone ? "phoneInvalid" : "required");
  if (values.email && !isEmail(values.email)) fields.email = t("emailInvalid");
  if (idNumber && !idType) fields.idDocumentType = t("required");
  if (idType && !idNumber) fields.idDocumentNumber = t("required");
  if (values.emergencyContactPhone && !emergencyPhone) {
    fields.emergencyContactPhone = t("phoneInvalid");
  }
  if (!phone || Object.keys(fields).length) return { fields, values };

  const data = {
    fullName: values.fullName,
    fullNameAr: values.fullNameAr || null,
    phone,
    email: values.email || null,
    nationality: oneOf(COUNTRIES, values.nationality) ?? null,
    idDocumentType: idType ?? null,
    idDocumentNumber: idNumber || null,
    emergencyContactName: values.emergencyContactName || null,
    emergencyContactPhone: emergencyPhone,
  };
  let saved: Schemas["TenantDetails"];
  try {
    saved = id
      ? await apiPatch("/api/v1/tenants/{tenant_id}", { tenant_id: id }, data)
      : await apiPost("/api/v1/tenants", data);
  } catch (error) {
    return { ...(await explain(error)), values };
  }
  return redirect({ href: `/tenants/${saved.id}`, locale: await getLocale() });
}

export async function deleteTenant(id: string): Promise<FormState> {
  try {
    await apiDelete("/api/v1/tenants/{tenant_id}", { tenant_id: id });
  } catch (error) {
    // Already deleted, for example by a double click: the list is the right place.
    if (!(error instanceof ApiError && error.code === "NOT_FOUND")) return explain(error);
  }
  return redirect({ href: "/tenants", locale: await getLocale() });
}

export async function archiveTenant(id: string): Promise<FormState> {
  return change("/api/v1/tenants/{tenant_id}/archive", id);
}

export async function restoreTenant(id: string): Promise<FormState> {
  return change("/api/v1/tenants/{tenant_id}/restore", id);
}

async function change(
  path: "/api/v1/tenants/{tenant_id}/archive" | "/api/v1/tenants/{tenant_id}/restore",
  id: string,
): Promise<FormState> {
  try {
    await apiPost(path, undefined, { values: { tenant_id: id } });
  } catch (error) {
    return explain(error);
  }
  refresh();
  return {};
}

async function explain(error: unknown): Promise<FormState> {
  if (!(error instanceof ApiError)) throw error;
  const form = await getTranslations("form");
  const t = await getTranslations("tenants.problems");
  switch (error.code) {
    case "VALIDATION_ERROR":
      return {
        fields: Object.fromEntries(error.fields.map(({ field }) => [field, form("invalid")])),
      };
    case "TENANT_IN_USE":
      return { message: t("inUse") };
    case "TENANT_HAS_ACTIVE_LEASE":
      return { message: t("activeLease") };
    case "NOT_FOUND":
      return { message: t("gone") };
    default:
      return { message: form("tryLater") };
  }
}
