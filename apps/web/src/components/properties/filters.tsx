import Form from "next/form";
import { useLocale, useTranslations } from "next-intl";

import { FormField } from "@/components/ui/field";
import { quietButtonStyle } from "@/components/ui/styles";
import { getPathname } from "@/i18n/navigation";
import {
  CAZAS,
  PROPERTY_STATUSES,
  PROPERTY_TYPES,
  type PropertyFilters,
} from "@/lib/properties/options";
import { sortedByLabel } from "@/lib/sorted";

/** Kept in the address, so filters survive a reload and going back. */
export function Filters({ filters }: { filters: PropertyFilters }) {
  const locale = useLocale();
  const t = useTranslations("properties.filters");
  const types = useTranslations("propertyType");
  const statuses = useTranslations("propertyStatus");
  const cazas = useTranslations("caza");
  const all = { value: "", label: t("all") };
  return (
    <Form
      action={getPathname({ href: "/properties", locale })}
      className="grid grid-cols-2 items-end gap-4 lg:grid-cols-5"
    >
      <div className="col-span-2 lg:col-span-1">
        <FormField field={{ name: "q", label: t("search") }} value={filters.q} />
      </div>
      <FormField
        field={{
          name: "status",
          label: t("status"),
          type: "select",
          options: [all, ...PROPERTY_STATUSES.map((value) => ({ value, label: statuses(value) }))],
        }}
        value={filters.status}
      />
      <FormField
        field={{
          name: "type",
          label: t("type"),
          type: "select",
          options: [all, ...PROPERTY_TYPES.map((value) => ({ value, label: types(value) }))],
        }}
        value={filters.type}
      />
      <FormField
        field={{
          name: "caza",
          label: t("caza"),
          type: "select",
          options: [all, ...sortedByLabel(CAZAS, cazas, locale)],
        }}
        value={filters.caza}
      />
      <button type="submit" className={quietButtonStyle}>
        {t("apply")}
      </button>
    </Form>
  );
}
