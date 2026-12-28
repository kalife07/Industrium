import { useTranslations } from "next-intl";

import { Money } from "@/components/dashboard/money";
import { ActionForm } from "@/components/ui/action-form";
import { Block } from "@/components/ui/block";
import type { Schemas } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { changeRent } from "@/lib/leases/actions";

import { Dates } from "./dates";

const isolated = (date: string) => ({ date: `\u2068${formatDate(date)}\u2069` });

/** What was agreed after the lease was signed, and the form to add to it. */
export function RentChanges({ lease }: { lease: Schemas["LeaseOut"] }) {
  const t = useTranslations("leases.rentChange");
  const { rentChanges, nextPeriodStart, currency } = lease;
  if (rentChanges.length === 0 && !nextPeriodStart) return null;
  return (
    <Block title={t("title")}>
      {rentChanges.length > 0 && (
        <ul className="flex flex-col divide-y divide-slate-200">
          {rentChanges.map((change, index) => (
            <li key={index} className="flex min-w-0 flex-col py-2">
              <span>
                {change.untilEnd ? (
                  t("untilEnd", isolated(change.startDate))
                ) : (
                  <Dates start={change.startDate} end={change.endDate} />
                )}
              </span>
              <span className="font-medium">
                <Money amount={change.amount} currency={currency} />
              </span>
              <span className="text-sm text-slate-600">
                {t("agreed", isolated(change.agreedOn))}
              </span>
              {change.note && (
                <span className="text-sm wrap-anywhere text-slate-600">
                  <bdi>{change.note}</bdi>
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
      {nextPeriodStart && (
        <>
          <p className="text-slate-700">
            {t("text")} {lease.finalPeriodAmount && t("shortLast")} {t("paper")}
          </p>
          <details>
            <summary className="cursor-pointer self-start py-2 text-blue-700">{t("open")}</summary>
            <div className="pt-3">
              <ActionForm
                action={changeRent.bind(null, lease.id)}
                values={{ startDate: nextPeriodStart }}
                fields={[
                  { name: "startDate", label: t("from"), type: "date", hint: t("fromHint") },
                  { name: "endDate", label: t("until"), type: "date", hint: t("untilHint") },
                  { name: "amount", label: t("amount"), type: "decimal" },
                  { name: "agreedOn", label: t("agreedOn"), type: "date" },
                  { name: "note", label: t("note"), type: "long", hint: t("noteHint") },
                ]}
                submit={t("submit")}
              />
            </div>
          </details>
        </>
      )}
    </Block>
  );
}
