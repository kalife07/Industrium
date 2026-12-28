import { getTranslations } from "next-intl/server";
import { Suspense } from "react";

import { PaymentList } from "@/components/payments/list";
import { Loading } from "@/components/ui/block";
import { ChoiceLinks } from "@/components/ui/choice-links";
import { buttonStyle, linkStyle } from "@/components/ui/styles";
import { Link } from "@/i18n/navigation";
import { requireAccount } from "@/lib/auth/account";
import { chosenPayments, readPaymentFilters, TIMES } from "@/lib/payments/options";

export default async function PaymentsPage({ searchParams }: PageProps<"/[locale]/payments">) {
  await requireAccount("landlord");
  const filters = readPaymentFilters(await searchParams);
  const t = await getTranslations("payments");
  const periods = await getTranslations("dashboard.period");
  const { leaseId, tenantId } = filters;
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">{t("title")}</h1>
        <Link
          href={{
            pathname: "/payments/new",
            query: chosenPayments({ period: "all", leaseId, tenantId }),
          }}
          prefetch={false}
          className={buttonStyle}
        >
          {t("add")}
        </Link>
      </div>
      {(leaseId || tenantId) && (
        <p className="flex flex-wrap gap-x-3 gap-y-1">
          {t(leaseId ? "ofLease" : "ofTenant")}
          <Link href="/payments" className={linkStyle}>
            {t("clear")}
          </Link>
        </p>
      )}
      <ChoiceLinks
        label={t("show")}
        pathname="/payments"
        current={filters.period}
        choices={TIMES.map((period) => ({
          value: period,
          label: period === "all" ? t("all") : periods(period),
          query: chosenPayments({ ...filters, period }),
        }))}
      />
      <Suspense
        key={JSON.stringify(filters)}
        fallback={<Loading height="h-64" label={t("loading")} />}
      >
        <PaymentList filters={filters} />
      </Suspense>
    </div>
  );
}
