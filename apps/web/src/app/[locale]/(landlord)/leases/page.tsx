import { getTranslations } from "next-intl/server";
import { Suspense } from "react";

import { LeaseList } from "@/components/leases/list";
import { Loading } from "@/components/ui/block";
import { ChoiceLinks } from "@/components/ui/choice-links";
import { buttonStyle, linkStyle } from "@/components/ui/styles";
import { Link } from "@/i18n/navigation";
import { requireAccount } from "@/lib/auth/account";
import { chosenLeases, LEASE_STATUSES, readLeaseFilters } from "@/lib/leases/options";

export default async function LeasesPage({ searchParams }: PageProps<"/[locale]/leases">) {
  await requireAccount("landlord");
  const filters = readLeaseFilters(await searchParams);
  const t = await getTranslations("leases");
  const statuses = await getTranslations("leaseStatus");
  const { propertyId, tenantId } = filters;
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">{t("title")}</h1>
        <Link
          href={{ pathname: "/leases/new", query: chosenLeases({ propertyId, tenantId, page: 1 }) }}
          className={buttonStyle}
        >
          {t("add")}
        </Link>
      </div>
      {(propertyId || tenantId) && (
        <p className="flex flex-wrap gap-x-3 gap-y-1">
          {t(propertyId ? "ofProperty" : "ofTenant")}
          <Link href="/leases" className={linkStyle}>
            {t("clear")}
          </Link>
        </p>
      )}
      <ChoiceLinks
        label={t("show")}
        pathname="/leases"
        current={filters.status ?? ""}
        choices={[
          { value: "", label: t("all"), query: chosenLeases({ ...filters, status: undefined }) },
          ...LEASE_STATUSES.map((status) => ({
            value: status,
            label: statuses(status),
            query: chosenLeases({ ...filters, status }),
          })),
        ]}
      />
      <Suspense
        key={JSON.stringify(filters)}
        fallback={<Loading height="h-64" label={t("loading")} />}
      >
        <LeaseList filters={filters} />
      </Suspense>
    </div>
  );
}
