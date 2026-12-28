"use server";

import { getLocale, getTranslations } from "next-intl/server";

import { redirect } from "@/i18n/navigation";

import { apiDelete, ApiError, apiPatch, apiPost, type Schemas } from "../api";
import { toDecimalText, westernDigits } from "../digits";
import { type FormState, read } from "../form";
import { oneOf } from "../options";
import { toE164 } from "../phone";
import { CAZAS, CHOSEN_STATUSES, PROPERTY_TYPES } from "./options";

const TEXTS = [
  "reference",
  "city",
  "neighborhood",
  "building",
  "floor",
  "ownerName",
  "ownerNameAr",
  "cadastralZone",
  "parcelNumber",
  "sectionNumber",
  "notes",
] as const;
const OTHERS = ["type", "status", "caza", "areaM2", "parkingSpaces", "hasStorage", "ownerPhone"];

/** Adds a property, or changes the one with this ID. */
export async function saveProperty(
  id: string | null,
  _: FormState,
  form: FormData,
): Promise<FormState> {
  const t = await getTranslations("form");
  const values: Record<string, string> = Object.fromEntries(
    [...TEXTS, ...OTHERS].map((name) => [name, read(form, name).trim()]),
  );
  const text = (name: (typeof TEXTS)[number]) => values[name] || null;
  const type = oneOf(PROPERTY_TYPES, values.type);
  const caza = oneOf(CAZAS, values.caza);
  const city = text("city");
  const area = values.areaM2 ? toDecimalText(values.areaM2) : null;
  const parking = westernDigits(values.parkingSpaces || "0");
  const phone = values.ownerPhone ? toE164(values.ownerPhone) : null;

  const fields: Record<string, string> = {};
  if (!type) fields.type = t("required");
  if (!caza) fields.caza = t("required");
  if (!city) fields.city = t("required");
  if (values.areaM2 && !area) fields.areaM2 = t("numberInvalid");
  if (!/^\d{1,3}$/.test(parking)) fields.parkingSpaces = t("numberInvalid");
  if (values.ownerPhone && !phone) fields.ownerPhone = t("phoneInvalid");
  if (!type || !caza || !city || Object.keys(fields).length) return { fields, values };

  // The form doesn't have it for a rented property: the status comes from the lease.
  const status = oneOf(CHOSEN_STATUSES, values.status);
  const data = {
    type,
    caza,
    city,
    reference: text("reference"),
    neighborhood: text("neighborhood"),
    building: text("building"),
    floor: text("floor"),
    areaM2: area,
    parkingSpaces: Number(parking),
    hasStorage: values.hasStorage === "on",
    ownerName: text("ownerName"),
    ownerNameAr: text("ownerNameAr"),
    ownerPhone: phone,
    cadastralZone: text("cadastralZone"),
    parcelNumber: text("parcelNumber"),
    sectionNumber: text("sectionNumber"),
    notes: text("notes"),
  };
  let saved: Schemas["PropertyOut"];
  try {
    saved = id
      ? await apiPatch("/api/v1/properties/{property_id}", { property_id: id }, { ...data, status })
      : await apiPost("/api/v1/properties", { ...data, status: status ?? "VACANT" });
  } catch (error) {
    return { ...(await explain(error)), values };
  }
  return redirect({ href: `/properties/${saved.id}`, locale: await getLocale() });
}

export async function deleteProperty(id: string): Promise<FormState> {
  try {
    await apiDelete("/api/v1/properties/{property_id}", { property_id: id });
  } catch (error) {
    // Already deleted, for example by a double click: the list is the right place.
    if (!(error instanceof ApiError && error.code === "NOT_FOUND")) return explain(error);
  }
  return redirect({ href: "/properties", locale: await getLocale() });
}

async function explain(error: unknown): Promise<FormState> {
  if (!(error instanceof ApiError)) throw error;
  const form = await getTranslations("form");
  const t = await getTranslations("properties.problems");
  switch (error.code) {
    case "VALIDATION_ERROR":
      return {
        fields: Object.fromEntries(error.fields.map(({ field }) => [field, form("invalid")])),
      };
    case "REFERENCE_ALREADY_USED":
      return { fields: { reference: t("referenceUsed") } };
    case "PROPERTY_HAS_ACTIVE_LEASE":
      return { message: t("rented") };
    case "PROPERTY_IN_USE":
      return { message: t("inUse") };
    case "NOT_FOUND":
      return { message: t("gone") };
    default:
      return { message: form("tryLater") };
  }
}
