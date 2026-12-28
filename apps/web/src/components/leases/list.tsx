import { useTranslations } from "next-intl";
import { getTranslations } from "next-intl/server";

import { Money } from "@/components/dashboard/money";
import { Parts, PropertyName } from "@/components/properties/place";
import { LoadError } from "@/components/ui/block";
import { Pages } from "@/components/ui/pages";
import { buttonStyle, cardLinkStyle, cardStyle, linkStyle } from "@/components/ui/styles";
import { Link } from "@/i18n/navigation";
import { apiGet, attempt, type Schemas } from "@/lib/api";
import { chosenLeases, type LeaseFilters } from "@/lib/leases/options";

import { Dates } from "./dates";
import { LeaseStatusBadge } from "./status-badge";

export async function LeaseList({ filters }: { filters: LeaseFilters }) {
  const list = await attempt(apiGet("/api/v1/leases", { query: filters }));
  if (!list) return <LoadError />;

  const t = await getTranslations("leases");
  const query = chosenLeases(filters);
  if (list.meta.total === 0) {
    const isFiltered = Object.keys(query).length > 0;
    return (
      <div className={`${cardStyle} flex flex-col items-start gap-4`}>
        <p className="text-slate-700">{t(isFiltered ? "noResults" : "none")}</p>
        {isFiltered ? (
          <Link href="/leases" className={linkStyle}>
            {t("clear")}
          </Link>
        ) : (
          <Link href="/leases/new" className={buttonStyle}>
            {t("add")}
          </Link>
        )}
      </div>
    );
  }
  return (
    <>
      <p className="text-sm text-slate-600">{t("count", { count: list.meta.total })}</p>
      <ul className="grid gap-4 md:grid-cols-2">
        {list.data.map((lease) => (
          <li key={lease.id} className="min-w-0">
            <LeaseCard lease={lease} />
          </li>
        ))}
      </ul>
      <Pages meta={list.meta} pathname="/leases" query={query} />
    </>
  );
}

function LeaseCard({ lease }: { lease: Schemas["LeaseOut"] }) {
  const alerts = useTranslations("dashboard.alerts");
  const { property, tenant } = lease;
  return (
    <Link href={`/leases/${lease.id}`} className={cardLinkStyle}>
      <span className="flex items-start justify-between gap-3">
        <span className="min-w-0 font-semibold wrap-anywhere">
          <bdi>{tenant.fullName}</bdi>
        </span>
        <LeaseStatusBadge status={lease.status} />
      </span>
      <span className="text-sm wrap-anywhere text-slate-600">
        <PropertyName property={property} />
        {" · "}
        <Parts parts={[property.building, property.city]} />
      </span>
      <span className="text-sm">
        <Dates start={lease.startDate} end={lease.endDate} />
      </span>
      <span className="text-sm">
        <Rent lease={lease} isNow={lease.status !== "DRAFT"} />
      </span>
      {lease.warnings.includes("PAST_AGREED_END") && (
        <span className="self-start rounded bg-amber-100 px-2 py-0.5 text-sm text-amber-950">
          {alerts("pastEnd")}
        </span>
      )}
    </Link>
  );
}

/** "$500.00 · Monthly", and whether some periods cost something else. `isNow`: today's rent
 * instead of the regular one. */
export function Rent({ lease, isNow = false }: { lease: Schemas["LeaseOut"]; isNow?: boolean }) {
  const t = useTranslations("leases.customRents");
  const frequencies = useTranslations("paymentFrequency");
  return (
    <>
      <Money
        amount={isNow ? lease.currentRentAmount : lease.rentAmount}
        currency={lease.currency}
      />
      {" · "}
      {frequencies(lease.paymentFrequency)}
      {lease.customRents.length + lease.rentChanges.length > 0 && ` · ${t("varies")}`}
    </>
  );
}
