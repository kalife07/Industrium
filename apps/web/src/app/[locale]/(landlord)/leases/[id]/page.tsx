import { getTranslations } from "next-intl/server";
import { Suspense } from "react";

import { Money } from "@/components/dashboard/money";
import { SignedLeases } from "@/components/documents/lease-documents";
import { Activate, ClosingActions } from "@/components/leases/actions";
import { Contract } from "@/components/leases/contract";
import { CustomRentList, CustomRents } from "@/components/leases/custom-rents";
import { Dates } from "@/components/leases/dates";
import { Rent } from "@/components/leases/list";
import { Notes } from "@/components/leases/notes";
import { RentChanges } from "@/components/leases/rent-changes";
import { PlannedSchedule, Schedule } from "@/components/leases/schedule";
import { LeaseStatusBadge } from "@/components/leases/status-badge";
import { LeasePayments } from "@/components/payments/list";
import { Parts, PropertyName } from "@/components/properties/place";
import { Block, Loading } from "@/components/ui/block";
import { Facts } from "@/components/ui/facts";
import { linkStyle, quietButtonStyle } from "@/components/ui/styles";
import { Link } from "@/i18n/navigation";
import { apiGet, orNotFound } from "@/lib/api";
import { requireAccount } from "@/lib/auth/account";
import { formatDate } from "@/lib/format";
import { canBePaid } from "@/lib/leases/options";
import { readPage } from "@/lib/options";
import { todayInBeirut } from "@/lib/period";

export default async function LeasePage({
  params,
  searchParams,
}: PageProps<"/[locale]/leases/[id]">) {
  await requireAccount("landlord");
  const { id } = await params;
  const lease = await orNotFound(apiGet("/api/v1/leases/{lease_id}", { values: { lease_id: id } }));
  const t = await getTranslations("leases");
  const { property, tenant, protectedEndDate } = lease;
  const today = todayInBeirut();
  const isDraft = lease.status === "DRAFT";
  const canRenew = ["ACTIVE", "ENDED"].includes(lease.status) && !lease.renewalLeaseId;
  const otherLease = (leaseId: string | null, label: string) =>
    leaseId && (
      <Link href={`/leases/${leaseId}`} className={linkStyle}>
        {label}
      </Link>
    );
  return (
    <div className="flex flex-col gap-5">
      <Link href="/leases" className={`${linkStyle} self-start`}>
        {t("back")}
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex min-w-0 flex-col gap-2">
          <h1 className="text-2xl font-semibold wrap-anywhere">
            <Link href={`/tenants/${tenant.id}`} className="underline-offset-4 hover:underline">
              <bdi>{tenant.fullName}</bdi>
            </Link>
          </h1>
          <p className="wrap-anywhere">
            <Link href={`/properties/${property.id}`} className={linkStyle}>
              <PropertyName property={property} />
            </Link>
            <span className="text-slate-600">
              {" · "}
              <Parts parts={[property.building, property.city]} />
            </span>
          </p>
          <div>
            <LeaseStatusBadge status={lease.status} />
          </div>
        </div>
        {isDraft && (
          <Link href={`/leases/${id}/edit`} className={quietButtonStyle}>
            {t("edit")}
          </Link>
        )}
        {canRenew && (
          <Link href={`/leases/${id}/renew`} className={quietButtonStyle}>
            {t("renew.open")}
          </Link>
        )}
      </div>

      {lease.warnings.length > 0 && (
        <ul className="flex flex-col gap-2 rounded-xl bg-amber-100 p-5 text-amber-950">
          {lease.warnings.map((warning) => (
            <li key={warning}>
              {t.rich(`warnings.${warning}`, {
                date: protectedEndDate ? formatDate(protectedEndDate) : "",
                n: (chunks) => <bdi className="whitespace-nowrap">{chunks}</bdi>,
              })}
            </li>
          ))}
        </ul>
      )}

      <div className="grid items-start gap-5 lg:grid-cols-2">
        <Block title={t("groups.terms")}>
          <p className="font-medium">
            <Dates start={lease.startDate} end={lease.endDate} />
          </p>
          <Facts
            facts={[
              [t("groups.rent"), <Rent key="rent" lease={lease} />],
              [
                t("fields.currentRentAmount"),
                !isDraft && lease.currentRentAmount !== lease.rentAmount && (
                  <Money amount={lease.currentRentAmount} currency={lease.currency} />
                ),
              ],
              [
                t("fields.finalPeriodAmount"),
                lease.finalPeriodAmount && (
                  <Money amount={lease.finalPeriodAmount} currency={lease.currency} />
                ),
              ],
              [
                t("fields.yearlyRent"),
                lease.yearlyRent && <Money amount={lease.yearlyRent} currency={lease.currency} />,
              ],
              [t("fields.isSeasonal"), t(lease.isSeasonal ? "seasonal.yes" : "seasonal.no")],
              [t("fields.protectedEndDate"), protectedEndDate && formatDate(protectedEndDate)],
              [t("fields.signedOn"), lease.signedOn && formatDate(lease.signedOn)],
              [t("fields.terminatedOn"), lease.terminatedOn && formatDate(lease.terminatedOn)],
              [t("renew.previous"), otherLease(lease.previousLeaseId, t("open"))],
              [t("renew.next"), otherLease(lease.renewalLeaseId, t("open"))],
            ]}
          />
          {!isDraft && lease.customRents.length > 0 && (
            <div className="flex flex-col gap-1">
              <h3 className="font-medium">{t("customRents.title")}</h3>
              <CustomRentList lease={lease} />
            </div>
          )}
        </Block>
        {isDraft && (
          <Suspense fallback={<Loading height="h-40" label={t("loading")} />}>
            <CustomRents lease={lease} />
          </Suspense>
        )}
        <RentChanges lease={lease} />
        <Contract lease={lease} />
        {isDraft && <Activate lease={lease} today={today} />}
        {(canBePaid(lease) || lease.hasPayments) && (
          <Suspense fallback={<Loading height="h-40" label={t("loading")} />}>
            <LeasePayments lease={lease} />
          </Suspense>
        )}
        {lease.status !== "CANCELLED" && (
          <Suspense fallback={<Loading height="h-40" label={t("loading")} />}>
            <SignedLeases leaseId={id} />
          </Suspense>
        )}
        <Notes lease={lease} />
      </div>

      <Suspense fallback={<Loading height="h-64" label={t("loading")} />}>
        {isDraft ? (
          <PlannedSchedule leaseId={id} />
        ) : (
          <Schedule leaseId={id} currency={lease.currency} page={readPage(await searchParams)} />
        )}
      </Suspense>

      <ClosingActions lease={lease} today={today} />
    </div>
  );
}
