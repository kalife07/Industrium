import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";

import { Alerts } from "@/components/dashboard/alerts";
import { IncomeChart } from "@/components/dashboard/income-chart";
import { Loading } from "@/components/ui/block";
import { ChoiceLinks } from "@/components/ui/choice-links";
import { Summary } from "@/components/dashboard/summary";
import { requireAccount } from "@/lib/auth/account";
import { PERIODS, readPeriod } from "@/lib/period";

export default async function DashboardPage({
  params,
  searchParams,
}: PageProps<"/[locale]/dashboard">) {
  await requireAccount("landlord");
  const locale = (await params).locale as Locale;
  const query = await searchParams;
  const period = readPeriod(query.period);
  const currency = query.currency === "LBP" ? "LBP" : "USD";
  const t = await getTranslations("dashboard");

  return (
    <div className="flex flex-col gap-5">
      <h1 className="text-2xl font-semibold">{t("title")}</h1>
      <ChoiceLinks
        pathname="/dashboard"
        label={t("period.label")}
        current={period}
        choices={PERIODS.map((value) => ({
          value,
          label: t(`period.${value}`),
          query: { period: value, currency },
        }))}
      />
      {/* Each part arrives by itself, so a slow one doesn't hold back the others. */}
      <Suspense key={period} fallback={<Loading height="h-72" label={t("loading")} />}>
        <Summary period={period} locale={locale} />
      </Suspense>
      <Suspense key={currency} fallback={<Loading height="h-80" label={t("loading")} />}>
        <IncomeChart currency={currency} period={period} locale={locale} />
      </Suspense>
      <Suspense fallback={<Loading height="h-64" label={t("loading")} />}>
        <Alerts locale={locale} />
      </Suspense>
    </div>
  );
}
