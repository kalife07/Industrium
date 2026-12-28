import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";

import { directionOf } from "@/i18n/routing";
import { apiGet, attempt, type Schemas } from "@/lib/api";
import { formatCompact, formatMoney, formatMonth } from "@/lib/format";
import type { Period } from "@/lib/period";
import { axisMaximum } from "@/lib/scale";

import { Block, LoadError } from "@/components/ui/block";
import { ChoiceLinks } from "@/components/ui/choice-links";
import { Money } from "./money";

// Two steps of one blue: the paid part of a bar, and the rest of what was expected.
const PAID = "bg-[#2370cd]";
const REST = "bg-[#84b9f3]";

/** Last 12 months. Each bar is the rent expected, filled up to what was collected. */
export async function IncomeChart({
  currency,
  period,
  locale,
}: {
  currency: Schemas["Currency"];
  period: Period;
  locale: Locale;
}) {
  const income = await attempt(
    apiGet("/api/v1/dashboard/income-by-month", { query: { currency } }),
  );
  if (!income) return <LoadError />;

  const t = await getTranslations("dashboard.chart");
  const { months } = income;
  // Numbers only decide how tall a bar is. The amounts shown are the API's own text.
  const top = axisMaximum(Math.max(...months.map((month) => Number(month.expected))));
  const height = (amount: number) => `${(amount / top) * 100}%`;

  return (
    <Block
      title={t("title")}
      aside={
        <ChoiceLinks
          pathname="/dashboard"
          label={t("currency")}
          current={currency}
          choices={(["USD", "LBP"] as const).map((value) => ({
            value,
            label: value,
            query: { period, currency: value },
          }))}
        />
      }
    >
      {top === 0 ? (
        <p className="text-slate-600">{t("empty", { currency })}</p>
      ) : (
        <>
          <ul className="flex flex-wrap gap-x-5 gap-y-1 text-sm text-slate-700">
            <Key color={PAID} label={t("collected")} />
            <Key color={REST} label={t("notCollected")} />
          </ul>
          {/* Time runs from left to right in every language, so charts are not mirrored. */}
          <div dir="ltr" className="flex gap-2 text-xs text-slate-600">
            <div className="flex h-48 flex-col justify-between text-end tabular-nums" aria-hidden>
              {[top, top / 2, 0].map((tick) => (
                <bdi key={tick} className="-my-2 whitespace-nowrap">
                  {formatCompact(tick, locale)}
                </bdi>
              ))}
            </div>
            <div className="relative grow">
              <div className="absolute inset-x-0 top-0 flex h-48 flex-col justify-between">
                {[0, 1, 2].map((line) => (
                  <div key={line} className="border-t border-slate-200" />
                ))}
              </div>
              <ol className="relative flex">
                {months.map(({ month, expected, collected }, index) => {
                  const rest = Number(expected) - Number(collected);
                  const [year, number] = month.split("-");
                  const name = formatMonth(month, locale);
                  return (
                    <li
                      key={month}
                      tabIndex={0}
                      className="group relative min-w-0 flex-1 rounded focus-visible:outline-2 focus-visible:outline-blue-700"
                    >
                      <div className="flex h-48 flex-col items-center justify-end gap-0.5 px-0.5 group-hover:bg-slate-900/5 group-focus:bg-slate-900/5">
                        {rest > 0 && (
                          <div
                            className={`${REST} min-h-0.5 w-full max-w-6 rounded-t`}
                            style={{ height: height(rest) }}
                          />
                        )}
                        {Number(collected) > 0 && (
                          <div
                            className={`${PAID} min-h-0.5 w-full max-w-6 ${rest > 0 ? "" : "rounded-t"}`}
                            style={{ height: height(Number(collected)) }}
                          />
                        )}
                      </div>
                      <p className="pt-1.5 text-center leading-tight" aria-hidden>
                        {number}
                        {(index === 0 || number === "01") && <span className="block">{year}</span>}
                      </p>
                      {/* Opens towards the middle of the chart, so it never leaves the screen. */}
                      <div
                        className={`pointer-events-none absolute top-0 z-10 hidden w-max group-hover:block group-focus:block ${index < months.length / 2 ? "start-full" : "end-full"}`}
                      >
                        <div
                          dir={directionOf(locale)}
                          className="rounded-lg border border-slate-200 bg-white p-3 text-sm text-slate-700 shadow-lg"
                        >
                          <p className="font-medium text-slate-900">{name}</p>
                          <p>
                            {t("collected")}{" "}
                            <strong className="font-semibold text-slate-900">
                              <Money amount={collected} currency={currency} />
                            </strong>
                          </p>
                          <p>
                            {t("expected")}{" "}
                            <strong className="font-semibold text-slate-900">
                              <Money amount={expected} currency={currency} />
                            </strong>
                          </p>
                        </div>
                      </div>
                    </li>
                  );
                })}
              </ol>
            </div>
          </div>
          <details className="text-sm">
            <summary className="cursor-pointer py-2 text-blue-700">{t("table")}</summary>
            <table className="w-full tabular-nums">
              <thead>
                <tr className="text-slate-600">
                  <th className="py-1.5 text-start font-medium">{t("month")}</th>
                  <th className="py-1.5 text-end font-medium">{t("collected")}</th>
                  <th className="py-1.5 text-end font-medium">{t("expected")}</th>
                </tr>
              </thead>
              <tbody>
                {months.map(({ month, expected, collected }) => (
                  <tr key={month} className="border-t border-slate-200">
                    <th scope="row" className="py-1.5 text-start font-normal">
                      {formatMonth(month, locale)}
                    </th>
                    <td className="py-1.5 text-end">
                      <bdi>{formatMoney(collected, currency, locale)}</bdi>
                    </td>
                    <td className="py-1.5 text-end">
                      <bdi>{formatMoney(expected, currency, locale)}</bdi>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
        </>
      )}
    </Block>
  );
}

function Key({ color, label }: { color: string; label: string }) {
  return (
    <li className="flex items-center gap-2">
      <span className={`${color} size-3 rounded-sm`} aria-hidden />
      {label}
    </li>
  );
}
