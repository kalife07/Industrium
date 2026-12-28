import { useTranslations } from "next-intl";
import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";

import { apiGet, attempt, type Schemas } from "@/lib/api";
import { Link } from "@/i18n/navigation";
import { formatDate } from "@/lib/format";

import { Block, LoadError } from "@/components/ui/block";
import { linkStyle } from "@/components/ui/styles";
import { Money } from "./money";

export async function Alerts({ locale }: { locale: Locale }) {
  const alerts = await attempt(apiGet("/api/v1/dashboard/alerts"));
  if (!alerts) return <LoadError />;

  const t = await getTranslations({ locale, namespace: "dashboard.alerts" });
  const { overdue, endingLeases } = alerts;
  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <Block title={t("overdue", { count: overdue.total })}>
        <List empty={t("noOverdue")} shown={overdue.items.length} total={overdue.total}>
          {overdue.items.map((row) => (
            <Item key={row.lease.id} {...row}>
              <p className="font-semibold">
                <Money amount={row.overdueAmount} currency={row.currency} />
              </p>
              <p className="text-sm text-slate-600">{t("daysLate", { count: row.daysOverdue })}</p>
              <Link
                href={{ pathname: "/payments/new", query: { leaseId: row.lease.id } }}
                prefetch={false}
                className={`${linkStyle} text-sm`}
              >
                {t("recordPayment")}
              </Link>
            </Item>
          ))}
        </List>
      </Block>
      <Block title={t("ending", { count: endingLeases.total })}>
        <List empty={t("noEnding")} shown={endingLeases.items.length} total={endingLeases.total}>
          {endingLeases.items.map((row) => (
            <Item key={row.lease.id} {...row}>
              <p className="font-semibold">
                <bdi>{formatDate(row.endDate)}</bdi>
              </p>
              {row.isPastEnd && <p className="text-sm text-slate-600">{t("pastEnd")}</p>}
              {row.isProtected && row.protectedEndDate && (
                <p className="mt-1 rounded bg-amber-100 px-2 py-0.5 text-sm text-amber-950">
                  {t.rich("protected", {
                    date: formatDate(row.protectedEndDate),
                    n: (chunks) => <bdi>{chunks}</bdi>,
                  })}
                </p>
              )}
            </Item>
          ))}
        </List>
      </Block>
    </div>
  );
}

function List({
  empty,
  shown,
  total,
  children,
}: {
  empty: string;
  shown: number;
  total: number;
  children: React.ReactNode;
}) {
  const t = useTranslations("dashboard.alerts");
  if (shown === 0) return <p className="text-slate-600">{empty}</p>;
  return (
    <>
      <ul className="divide-y divide-slate-200">{children}</ul>
      {total > shown && (
        <p className="text-sm text-slate-600">{t("firstOnly", { shown, total })}</p>
      )}
    </>
  );
}

function Item({
  lease,
  tenant,
  property,
  children,
}: {
  lease: Schemas["LeaseRef"];
  tenant: Schemas["TenantRef"];
  property: Schemas["PropertyRef"];
  children: React.ReactNode;
}) {
  const t = useTranslations("propertyType");
  const alerts = useTranslations("dashboard.alerts");
  const place = [t(property.type), property.reference, property.building, property.city];
  return (
    <li className="flex items-start justify-between gap-4 py-3">
      <div className="min-w-0">
        <p>
          <Link
            href={`/tenants/${tenant.id}`}
            className="font-medium underline-offset-4 hover:underline"
          >
            <bdi>{tenant.fullName}</bdi>
          </Link>
        </p>
        <Link
          href={`/properties/${property.id}`}
          className="text-sm text-slate-600 underline-offset-4 hover:underline"
        >
          {place
            .filter((part) => part !== null)
            .map((part, index) => (
              <span key={index}>
                {index > 0 && " · "}
                <bdi>{part}</bdi>
              </span>
            ))}
        </Link>
      </div>
      <div className="flex shrink-0 flex-col items-end text-end">
        {children}
        <Link href={`/leases/${lease.id}`} className={`${linkStyle} text-sm`}>
          {alerts("openLease")}
        </Link>
      </div>
    </li>
  );
}
