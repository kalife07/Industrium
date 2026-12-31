import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";

import { ActionForm, type FieldGroup } from "@/components/ui/action-form";
import { cardStyle, quietButtonStyle } from "@/components/ui/styles";
import type { Field } from "@/components/ui/field";
import { Link } from "@/i18n/navigation";
import { apiGet, everyPage, type Schemas } from "@/lib/api";
import { nextDay } from "@/lib/dates";
import { withoutZeros } from "@/lib/digits";
import { renewLease, saveLease } from "@/lib/leases/actions";
import { CURRENCIES, FREQUENCIES, type LeaseFieldName } from "@/lib/leases/options";

type Lease = Schemas["LeaseOut"];

/** A new draft, or a change to one. `values` is what a new one starts with. */
export async function LeaseForm({
  lease,
  values = {},
  locale,
}: {
  lease?: Lease;
  values?: Partial<Record<LeaseFieldName, string>>;
  locale: Locale;
}) {
  const t = await getTranslations("leases");
  const isRenewal = Boolean(lease?.previousLeaseId);
  const parties = isRenewal ? null : await chooseParties(locale);
  if (parties && !(parties.properties.length && parties.tenants.length)) {
    return (
      <div className={`${cardStyle} flex flex-col items-start gap-4`}>
        <p className="text-slate-700">{t("needBoth")}</p>
        <div className="flex flex-wrap gap-3">
          {parties.properties.length === 0 && (
            <Link href="/properties/new" className={quietButtonStyle}>
              {t("addProperty")}
            </Link>
          )}
          {parties.tenants.length === 0 && (
            <Link href="/tenants/new" className={quietButtonStyle}>
              {t("addTenant")}
            </Link>
          )}
        </div>
      </div>
    );
  }
  const none = { value: "", label: (await getTranslations("form"))("choose") };
  const seasonal: Field = {
    name: "isSeasonal",
    label: t("fields.isSeasonal"),
    type: "select",
    options: [
      none,
      { value: "no", label: t("seasonal.no") },
      { value: "yes", label: t("seasonal.yes") },
    ],
    hint: t("hints.isSeasonal"),
  };
  const select = (name: "propertyId" | "tenantId", options: Field["options"] = []): Field => ({
    name,
    label: t(`fields.${name}`),
    type: "select",
    options: [none, ...options],
  });
  const partyFields = parties && [
    select("propertyId", parties.properties),
    select("tenantId", parties.tenants),
  ];
  return (
    <ActionForm
      action={saveLease.bind(null, lease?.id ?? null, isRenewal)}
      submit={t("save")}
      values={lease ? toValues(lease) : values}
      groups={[
        ...(partyFields ? [{ title: t("groups.parties"), fields: partyFields }] : []),
        ...(await termGroups(seasonal)),
      ]}
    />
  );
}

export async function RenewalForm({ lease }: { lease: Lease }) {
  const t = await getTranslations("leases");
  const { rentAmount, currency, paymentFrequency } = toValues(lease);
  // A rent that was changed until the end is the one to go on with.
  const changed = lease.rentChanges.findLast((change) => change.untilEnd)?.amount;
  return (
    <ActionForm
      action={renewLease.bind(null, lease.id)}
      submit={t("renew.submit")}
      values={{
        startDate: nextDay(lease.endDate),
        rentAmount: changed ? withoutZeros(changed) : rentAmount,
        currency,
        paymentFrequency,
        notes: lease.notes ?? "",
      }}
      groups={await termGroups()}
    />
  );
}

async function termGroups(seasonal?: Field): Promise<FieldGroup[]> {
  const t = await getTranslations("leases");
  const frequencies = await getTranslations("paymentFrequency");
  const none = { value: "", label: (await getTranslations("form"))("choose") };
  return [
    {
      title: t("groups.dates"),
      fields: [
        { name: "startDate", label: t("fields.startDate"), type: "date" },
        { name: "endDate", label: t("fields.endDate"), type: "date", hint: t("hints.endDate") },
        ...(seasonal ? [seasonal] : []),
        { name: "signedOn", label: t("fields.signedOn"), type: "date", hint: t("hints.signedOn") },
      ],
    },
    {
      title: t("groups.rent"),
      fields: [
        {
          name: "rentAmount",
          label: t("fields.rentAmount"),
          type: "decimal",
          hint: t("hints.rentAmount"),
        },
        {
          name: "currency",
          label: t("fields.currency"),
          type: "select",
          options: [
            none,
            ...CURRENCIES.map((value) => ({ value, label: t(`currencies.${value}`) })),
          ],
          hint: t("hints.currency"),
        },
        {
          name: "paymentFrequency",
          label: t("fields.paymentFrequency"),
          type: "select",
          options: [none, ...FREQUENCIES.map((value) => ({ value, label: frequencies(value) }))],
        },
        {
          name: "finalPeriodAmount",
          label: t("fields.finalPeriodAmount"),
          type: "decimal",
          hint: t("hints.finalPeriodAmount"),
        },
      ],
    },
    {
      title: t("groups.notes"),
      fields: [{ name: "notes", label: t("fields.notes"), type: "long", hint: t("hints.notes") }],
    },
  ];
}

async function chooseParties(locale: Locale) {
  const types = await getTranslations("propertyType");
  const statuses = await getTranslations("propertyStatus");
  const [properties, tenants] = await Promise.all([
    everyPage((page) => apiGet("/api/v1/properties", { query: page })),
    everyPage((page) => apiGet("/api/v1/tenants", { query: page })),
  ]);
  const { compare } = new Intl.Collator(locale, { numeric: true });
  const sorted = (options: { value: string; label: string }[]) =>
    options.sort((a, b) => compare(a.label, b.label));
  return {
    properties: sorted(
      properties.map(({ id, reference, building, city, type, status }) => ({
        value: id,
        label: `${[building, reference, types(type), city].filter(Boolean).join(" · ")} (${statuses(status)})`,
      })),
    ),
    tenants: sorted(
      // The mark keeps "+961…" in order inside Arabic text.
      tenants.map(({ id, fullName, phone }) => ({
        value: id,
        label: `${fullName} · \u2066${phone}\u2069`,
      })),
    ),
  };
}

function toValues(lease: Lease): Record<LeaseFieldName, string> {
  return {
    propertyId: lease.propertyId,
    tenantId: lease.tenantId,
    startDate: lease.startDate,
    endDate: lease.endDate,
    isSeasonal: lease.isSeasonal ? "yes" : "no",
    signedOn: lease.signedOn ?? "",
    rentAmount: withoutZeros(lease.rentAmount),
    currency: lease.currency,
    paymentFrequency: lease.paymentFrequency,
    finalPeriodAmount: withoutZeros(lease.finalPeriodAmount ?? ""),
    notes: lease.notes ?? "",
  };
}
