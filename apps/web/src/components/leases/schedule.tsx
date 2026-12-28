import { useLocale, useTranslations } from "next-intl";
import { getTranslations } from "next-intl/server";
import { cache } from "react";

import { Money } from "@/components/dashboard/money";
import { Block, LoadError } from "@/components/ui/block";
import { Pages } from "@/components/ui/pages";
import { apiGet, attempt, type Schemas } from "@/lib/api";
import { formatDate, formatMoney } from "@/lib/format";

type Row = Schemas["PlannedCharge"] & Partial<Schemas["RentChargeOut"]>;

/** What activating the draft would create. Two parts of the page need it. */
export const getPreview = cache((leaseId: string) =>
  attempt(apiGet("/api/v1/leases/{lease_id}/schedule-preview", { values: { lease_id: leaseId } })),
);

export async function PlannedSchedule({ leaseId }: { leaseId: string }) {
  const preview = await getPreview(leaseId);
  if (!preview) return <LoadError />;
  const t = await getTranslations("leases.schedule");
  return (
    <Block
      title={t("planned")}
      aside={
        <p>
          {t("total")} <Money amount={preview.total} currency={preview.currency} />
        </p>
      }
    >
      <Charges rows={preview.charges} currency={preview.currency} />
    </Block>
  );
}

export async function Schedule({
  leaseId,
  currency,
  page,
}: {
  leaseId: string;
  currency: Schemas["Currency"];
  page: number;
}) {
  const charges = await attempt(
    apiGet("/api/v1/leases/{lease_id}/rent-charges", {
      values: { lease_id: leaseId },
      query: { page, pageSize: 60 },
    }),
  );
  if (!charges) return <LoadError />;
  const t = await getTranslations("leases.schedule");
  return (
    <Block title={t("title")}>
      <Charges rows={charges.data} currency={currency} />
      <Pages meta={charges.meta} pathname={`/leases/${leaseId}`} query={{}} />
    </Block>
  );
}

function Charges({ rows, currency }: { rows: Row[]; currency: Schemas["Currency"] }) {
  const t = useTranslations("leases.schedule");
  if (rows.length === 0) return <p className="text-slate-600">{t("none")}</p>;
  return (
    <table className="w-full text-start">
      <thead className="text-sm text-slate-600">
        <tr>
          <th className="pb-2 text-start font-medium">{t("period")}</th>
          <th className="pb-2 text-end font-medium">{t("amount")}</th>
          <th className="pb-2 ps-3 text-end font-medium">{t("status")}</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-slate-200">
        {rows.map((row) => (
          <tr key={row.sequence} className="align-top">
            <td className="py-2.5">
              <span className="block">
                <bdi>{formatDate(row.periodStart)}</bdi>
              </span>
              <span className="block text-sm text-slate-600">
                <bdi>{formatDate(row.periodEnd)}</bdi>
              </span>
            </td>
            <td className={`py-2.5 text-end ${row.voidedAt ? "text-slate-500 line-through" : ""}`}>
              <Money amount={row.amount} currency={currency} />
            </td>
            <td className="py-2.5 ps-3 text-end">
              <ChargeStatus row={row} currency={currency} />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function ChargeStatus({ row, currency }: { row: Row; currency: Schemas["Currency"] }) {
  const t = useTranslations("leases.schedule");
  const locale = useLocale();
  if (row.voidedAt) {
    return (
      <>
        <span className="block">{t("voided")}</span>
        <span className="block text-sm wrap-anywhere text-slate-600">
          <bdi>{row.voidReason}</bdi>
        </span>
      </>
    );
  }
  const { paymentStatus: status, outstandingAmount: left } = row;
  if (!status || !left) return t("PLANNED");
  return (
    <>
      <span className={row.isOverdue ? "font-medium text-red-700" : ""}>
        {t(row.isOverdue ? "OVERDUE" : status)}
      </span>
      {status === "PARTIAL" && (
        <span className="block text-sm text-slate-600">
          {t("left", { amount: `\u2068${formatMoney(left, currency, locale)}\u2069` })}
        </span>
      )}
    </>
  );
}
