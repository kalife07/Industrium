import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";

import { ActionForm } from "@/components/ui/action-form";
import { Block, LoadError } from "@/components/ui/block";
import { Pages } from "@/components/ui/pages";
import { apiGet, attempt } from "@/lib/api";
import { formatDate, formatRate } from "@/lib/format";
import { todayInBeirut } from "@/lib/period";
import { setRate } from "@/lib/settings/actions";

export async function ExchangeRates({ page, locale }: { page: number; locale: Locale }) {
  const list = await attempt(apiGet("/api/v1/exchange-rates", { query: { page, pageSize: 10 } }));
  if (!list) return <LoadError />;
  const t = await getTranslations("settings.rate");
  return (
    <Block title={t("title")}>
      <p className="text-slate-700">{t("text")}</p>
      <ActionForm
        action={setRate}
        values={{ effectiveDate: todayInBeirut() }}
        fields={[
          { name: "rate", label: t("rate"), type: "decimal", hint: t("rateHint") },
          { name: "effectiveDate", label: t("effectiveDate"), type: "date" },
        ]}
        submit={t("submit")}
      />
      {list.data.length === 0 ? (
        <p className="text-slate-600">{t("none")}</p>
      ) : (
        <table className="w-full text-start">
          <thead className="text-sm text-slate-600">
            <tr>
              <th className="pb-2 text-start font-medium">{t("effectiveDate")}</th>
              <th className="pb-2 text-end font-medium">{t("rate")}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {list.data.map(({ id, effectiveDate, rate }) => (
              <tr key={id}>
                <td className="py-2.5">
                  <bdi>{formatDate(effectiveDate)}</bdi>
                </td>
                <td className="py-2.5 text-end font-medium">
                  <bdi>{formatRate(rate, locale)}</bdi>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <Pages meta={list.meta} pathname="/settings" query={{}} />
    </Block>
  );
}
