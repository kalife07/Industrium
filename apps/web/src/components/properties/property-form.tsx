import type { Locale, Messages } from "next-intl";
import { getTranslations } from "next-intl/server";

import { ActionForm } from "@/components/ui/action-form";
import type { Field } from "@/components/ui/field";
import { apiGet, attempt, type Schemas } from "@/lib/api";
import { saveProperty } from "@/lib/properties/actions";
import { type Building, CAZAS, CHOSEN_STATUSES, PROPERTY_TYPES } from "@/lib/properties/options";
import { sortedByLabel } from "@/lib/sorted";

type PropertyField = keyof Messages["properties"]["fields"];

export async function PropertyForm({
  property,
  building,
  locale,
}: {
  property?: Schemas["PropertyOut"];
  /** For a new unit in a building that already exists. */
  building?: Building | null;
  locale: Locale;
}) {
  const t = await getTranslations("properties");
  const form = await getTranslations("form");
  const types = await getTranslations("propertyType");
  const statuses = await getTranslations("propertyStatus");
  const cazas = await getTranslations("caza");
  // Only a help while typing, so the form works without it.
  const buildings = (await attempt(apiGet("/api/v1/buildings"))) ?? [];

  const choose = { value: "", label: form("choose") };
  const text = (name: PropertyField): Field => ({
    name,
    label: t(`fields.${name}`),
  });
  const status: Field = {
    name: "status",
    label: t("fields.status"),
    type: "select",
    options: CHOSEN_STATUSES.map((value) => ({ value, label: statuses(value) })),
  };
  return (
    <ActionForm
      action={saveProperty.bind(null, property?.id ?? null)}
      submit={t("save")}
      values={property ? toValues(property) : building ? inBuilding(building) : undefined}
      groups={[
        {
          title: t("groups.essentials"),
          fields: [
            {
              name: "type",
              label: t("fields.type"),
              type: "select",
              options: [choose, ...PROPERTY_TYPES.map((value) => ({ value, label: types(value) }))],
            },
            {
              name: "caza",
              label: t("fields.caza"),
              type: "select",
              options: [choose, ...sortedByLabel(CAZAS, cazas, locale)],
            },
            text("city"),
            ...(property?.currentLease ? [] : [status]),
          ],
        },
        {
          title: t("groups.details"),
          fields: [
            { ...text("reference"), hint: t("hints.reference") },
            { ...text("building"), suggestions: buildings },
            text("floor"),
            text("neighborhood"),
            { ...text("areaM2"), type: "decimal" },
            { ...text("parkingSpaces"), type: "integer" },
            { ...text("hasStorage"), type: "checkbox" },
          ],
        },
        {
          title: t("groups.owner"),
          fields: [
            { ...text("ownerName"), hint: t("hints.ownerName") },
            text("ownerNameAr"),
            { ...text("ownerPhone"), type: "tel", hint: form("phoneHint") },
          ],
        },
        {
          title: t("groups.titleDeed"),
          fields: [text("cadastralZone"), text("parcelNumber"), text("sectionNumber")],
        },
        {
          title: t("groups.notes"),
          fields: [{ ...text("notes"), type: "long", hint: t("hints.notes") }],
        },
      ]}
    />
  );
}

function inBuilding({ name, caza, city }: Building): Record<string, string> {
  return { building: name, caza, city };
}

function toValues(property: Schemas["PropertyOut"]): Record<string, string> {
  return {
    ...Object.fromEntries(
      Object.entries(property)
        .filter(([, value]) => typeof value === "string" || typeof value === "number")
        .map(([name, value]) => [name, String(value)]),
    ),
    hasStorage: property.hasStorage ? "on" : "",
  };
}
