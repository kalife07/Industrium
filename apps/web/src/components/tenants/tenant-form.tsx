import type { Locale, Messages } from "next-intl";
import { getTranslations } from "next-intl/server";

import { ActionForm } from "@/components/ui/action-form";
import type { Field } from "@/components/ui/field";
import type { Schemas } from "@/lib/api";
import { saveTenant } from "@/lib/tenants/actions";
import { countryOptions, ID_TYPES } from "@/lib/tenants/options";

type TenantField = keyof Messages["tenants"]["fields"];

export async function TenantForm({
  tenant,
  locale,
}: {
  tenant?: Schemas["TenantDetails"];
  locale: Locale;
}) {
  const t = await getTranslations("tenants");
  const form = await getTranslations("form");
  const idTypes = await getTranslations("idDocumentType");
  const none = { value: "", label: form("choose") };
  const text = (name: TenantField): Field => ({ name, label: t(`fields.${name}`) });
  return (
    <ActionForm
      action={saveTenant.bind(null, tenant?.id ?? null)}
      submit={t("save")}
      values={tenant && toValues(tenant)}
      groups={[
        {
          title: t("groups.contact"),
          fields: [
            { ...text("fullName"), hint: t("hints.fullName") },
            { ...text("fullNameAr"), hint: t("hints.fullNameAr") },
            { ...text("phone"), type: "tel", hint: t("hints.phone") },
            { ...text("email"), type: "email" },
          ],
        },
        {
          title: t("groups.identity"),
          fields: [
            { ...text("nationality"), type: "select", options: [none, ...countryOptions(locale)] },
            {
              ...text("idDocumentType"),
              type: "select",
              options: [none, ...ID_TYPES.map((value) => ({ value, label: idTypes(value) }))],
            },
            text("idDocumentNumber"),
          ],
        },
        {
          title: t("groups.emergency"),
          fields: [
            text("emergencyContactName"),
            { ...text("emergencyContactPhone"), type: "tel", hint: form("phoneHint") },
          ],
        },
      ]}
    />
  );
}

function toValues(tenant: Schemas["TenantDetails"]): Record<string, string> {
  return Object.fromEntries(
    Object.entries(tenant).filter(
      (entry): entry is [string, string] => typeof entry[1] === "string",
    ),
  );
}
