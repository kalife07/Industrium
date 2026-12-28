import { useTranslations } from "next-intl";
import { getLocale, getTranslations } from "next-intl/server";

import { Money } from "@/components/dashboard/money";
import { ActionForm } from "@/components/ui/action-form";
import { Block, LoadError } from "@/components/ui/block";
import type { Schemas } from "@/lib/api";
import { formatDate, formatMoney } from "@/lib/format";
import { addCustomRent, removeCustomRent } from "@/lib/leases/actions";
import { freePeriods } from "@/lib/leases/options";

import { Dates } from "./dates";
import { getPreview } from "./schedule";

type Lease = Schemas["LeaseOut"];

/** For a draft. The API accepts only whole payment periods, so no amount is ever divided. */
export async function CustomRents({ lease }: { lease: Lease }) {
  const preview = await getPreview(lease.id);
  if (!preview) return <LoadError />;
  const t = await getTranslations("leases.customRents");
  const [free] = freePeriods(lease, preview.charges);
  const example = (day: string) => ({ date: `\u2068${formatDate(day)}\u2069` });
  const regular = formatMoney(lease.rentAmount, lease.currency, await getLocale());
  return (
    <Block title={t("title")}>
      <p className="text-slate-700">{t("text", { amount: `\u2068${regular}\u2069` })}</p>
      <CustomRentList lease={lease} canRemove />
      {free && (
        <details>
          <summary className="cursor-pointer self-start py-2 text-blue-700">{t("open")}</summary>
          <div className="pt-3">
            <ActionForm
              action={addCustomRent.bind(null, lease.id)}
              fields={[
                {
                  name: "rentFrom",
                  label: t("from"),
                  type: "date",
                  hint: t("fromHint", example(free.periodStart)),
                },
                {
                  name: "rentUntil",
                  label: t("until"),
                  type: "date",
                  hint: t("untilHint", example(free.periodEnd)),
                },
                { name: "customAmount", label: t("amount"), type: "decimal" },
              ]}
              submit={t("submit")}
            />
          </div>
        </details>
      )}
    </Block>
  );
}

export function CustomRentList({
  lease: { id, customRents, currency },
  canRemove = false,
}: {
  lease: Lease;
  canRemove?: boolean;
}) {
  const t = useTranslations("leases.customRents");
  if (customRents.length === 0) return null;
  return (
    <ul className="flex flex-col divide-y divide-slate-200">
      {customRents.map(({ startDate, endDate, amount }) => (
        <li key={startDate} className="flex items-center justify-between gap-4 py-2">
          <span className="flex min-w-0 flex-col">
            <span>
              <Dates start={startDate} end={endDate} />
            </span>
            <span className="font-medium">
              <Money amount={amount} currency={currency} />
            </span>
          </span>
          {canRemove && (
            <ActionForm
              action={removeCustomRent.bind(null, id, startDate)}
              submit={t("remove")}
              tone="quiet"
            />
          )}
        </li>
      ))}
    </ul>
  );
}
