import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";

import type { Field } from "@/components/ui/field";
import { buttonStyle, cardStyle, linkStyle } from "@/components/ui/styles";
import { FormField } from "@/components/ui/field";
import { getPathname, Link } from "@/i18n/navigation";
import { routing } from "@/i18n/routing";
import { apiGet, attempt, everyPage, type Schemas } from "@/lib/api";
import { withoutZeros } from "@/lib/digits";
import { formatDate, formatMoney } from "@/lib/format";
import { canBePaid, CURRENCIES } from "@/lib/leases/options";
import { recordPayment } from "@/lib/payments/actions";
import { PAYMENT_METHODS } from "@/lib/payments/options";
import { todayInBeirut } from "@/lib/period";

import { PaymentForm } from "./payment-form";

type Lease = Schemas["LeaseOut"];

/** Of all tenants, or of one. */
export async function payableLeases(tenantId?: string): Promise<Lease[]> {
  const leases = await everyPage((page) =>
    apiGet("/api/v1/leases", { query: { ...page, tenantId } }),
  );
  return leases.filter(canBePaid);
}

/** To choose a lease from a list. */
export async function leaseOptions(leases: Lease[], locale: Locale, withTenant: boolean) {
  const types = await getTranslations("propertyType");
  const { compare } = new Intl.Collator(locale, { numeric: true });
  return leases
    .map(({ id, tenant, property: { reference, type, building, city }, startDate, endDate }) => {
      const dates = `\u2068${formatDate(startDate)}\u2069 – \u2068${formatDate(endDate)}\u2069`;
      const parts = [withTenant && tenant.fullName, reference, types(type), building, city, dates];
      return { value: id, label: parts.filter(Boolean).join(" · ") };
    })
    .sort((a, b) => compare(a.label, b.label));
}

/** The first step when the payment wasn't started from a lease. */
export async function ChooseLease({ leases, locale }: { leases: Lease[]; locale: Locale }) {
  const t = await getTranslations("payments");
  if (leases.length === 0) {
    return (
      <div className={`${cardStyle} flex flex-col items-start gap-4`}>
        <p className="text-slate-700">{t("noLease")}</p>
        <Link href="/leases" className={linkStyle}>
          {t("toLeases")}
        </Link>
      </div>
    );
  }
  const none = { value: "", label: (await getTranslations("form"))("choose") };
  return (
    <form
      action={getPathname({ href: "/payments/new", locale })}
      className={`${cardStyle} flex flex-col items-start gap-5`}
    >
      <div className="w-full">
        <FormField
          field={{
            name: "leaseId",
            label: t("fields.leaseId"),
            type: "select",
            options: [none, ...(await leaseOptions(leases, locale, true))],
          }}
        />
      </div>
      <button type="submit" className={buttonStyle}>
        {t("continue")}
      </button>
    </form>
  );
}

export async function NewPayment({
  lease,
  paymentKey,
  locale,
}: {
  lease: Lease;
  paymentKey: string;
  locale: Locale;
}) {
  const t = await getTranslations("payments");
  const methods = await getTranslations("paymentMethod");
  const currencies = await getTranslations("leases.currencies");
  const languages = await getTranslations("language");
  const none = { value: "", label: (await getTranslations("form"))("choose") };
  const [charges, rate, organization] = await Promise.all([
    everyPage((page) =>
      apiGet("/api/v1/leases/{lease_id}/rent-charges", {
        values: { lease_id: lease.id },
        query: page,
      }),
    ),
    attempt(apiGet("/api/v1/exchange-rates/current")),
    apiGet("/api/v1/organizations/current"),
  ]);
  const unpaid = charges.flatMap(({ id, periodStart, periodEnd, outstandingAmount: left }) =>
    left && /[1-9]/.test(left) // null when the charge is cancelled
      ? {
          id,
          dates: `\u2068${formatDate(periodStart)}\u2069 – \u2068${formatDate(periodEnd)}\u2069`,
          left: `\u2068${formatMoney(left, lease.currency, locale)}\u2069`,
        }
      : [],
  );
  const [oldest] = unpaid;

  const fields: Field[] = [
    {
      name: "amount",
      label: t("fields.amount"),
      type: "decimal",
      hint: oldest ? t("hints.amount", oldest) : t("hints.allPaid"),
    },
    {
      name: "currency",
      label: t("fields.currency"),
      type: "select",
      options: CURRENCIES.map((value) => ({ value, label: currencies(value) })),
      hint: t("hints.currency"),
    },
    {
      name: "method",
      label: t("fields.method"),
      type: "select",
      options: [none, ...PAYMENT_METHODS.map((value) => ({ value, label: methods(value) }))],
    },
    { name: "receivedOn", label: t("fields.receivedOn"), type: "date" },
    { name: "reference", label: t("fields.reference"), hint: t("hints.reference") },
    {
      name: "rentChargeId",
      label: t("fields.rentChargeId"),
      type: "select",
      options: [
        { value: "", label: t("oldestFirst") },
        ...unpaid.map(({ id, dates, left }) => ({ value: id, label: `${dates} (${left})` })),
      ],
    },
    {
      name: "receiptLocale",
      label: t("fields.receiptLocale"),
      type: "select",
      options: routing.locales.map((value) => ({ value, label: languages(value) })),
    },
  ];
  return (
    <PaymentForm
      action={recordPayment.bind(null, lease.id, lease.currency, paymentKey)}
      fields={fields}
      rateField={{
        name: "exchangeRate",
        label: t("fields.exchangeRate"),
        type: "decimal",
        hint: t(rate ? "hints.exchangeRate" : "hints.noRate"),
      }}
      rentIsInLbp={lease.currency === "LBP"}
      values={{
        currency: lease.currency,
        exchangeRate: rate ? withoutZeros(rate.rate) : "",
        receivedOn: todayInBeirut(),
        receiptLocale: organization.defaultLocale,
      }}
      labels={{
        period: t("period"),
        paid: t("paid"),
        stillOwed: t("stillOwed"),
        check: t("check.open"),
        checkTitle: t("check.title"),
        nothingOwed: t("check.nothingOwed"),
        credit: t("credit"),
        record: t("check.record"),
        change: t("check.change"),
      }}
    />
  );
}
