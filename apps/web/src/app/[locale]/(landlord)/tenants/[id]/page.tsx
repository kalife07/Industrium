import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";

import { IdCopies } from "@/components/documents/tenant-documents";
import { Parts, PropertyName } from "@/components/properties/place";
import { Balances } from "@/components/tenants/balance";
import { ActionForm } from "@/components/ui/action-form";
import { Block, Loading } from "@/components/ui/block";
import { Facts } from "@/components/ui/facts";
import { linkStyle, quietButtonStyle } from "@/components/ui/styles";
import { Link } from "@/i18n/navigation";
import { apiGet, orNotFound } from "@/lib/api";
import { requireAccount } from "@/lib/auth/account";
import { formatDate } from "@/lib/format";
import { archiveTenant, deleteTenant, restoreTenant } from "@/lib/tenants/actions";
import { countryName } from "@/lib/tenants/options";

const phoneLink = (phone: string | null) =>
  phone && (
    <a href={`tel:${phone}`} className={linkStyle}>
      {phone}
    </a>
  );

export default async function TenantPage({ params }: PageProps<"/[locale]/tenants/[id]">) {
  await requireAccount("landlord");
  const { id, locale } = await params;
  const tenant = await orNotFound(
    apiGet("/api/v1/tenants/{tenant_id}", { values: { tenant_id: id } }),
  );
  const t = await getTranslations("tenants");
  const idTypes = await getTranslations("idDocumentType");
  return (
    <div className="flex flex-col gap-5">
      <Link href="/tenants" className={`${linkStyle} self-start`}>
        {t("back")}
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex min-w-0 flex-col gap-2">
          <h1 className="text-2xl font-semibold wrap-anywhere">
            <bdi>{tenant.fullName}</bdi>
          </h1>
          {tenant.fullNameAr && (
            <p className="wrap-anywhere text-slate-600">
              <bdi>{tenant.fullNameAr}</bdi>
            </p>
          )}
        </div>
        <Link href={`/tenants/${id}/edit`} className={quietButtonStyle}>
          {t("edit")}
        </Link>
      </div>

      {tenant.archivedAt && (
        <div className="flex flex-col items-start gap-4 rounded-xl bg-slate-200 p-5">
          <p>{t("isArchived")}</p>
          <ActionForm action={restoreTenant.bind(null, id)} submit={t("restore")} />
        </div>
      )}

      <div className="grid items-start gap-5 lg:grid-cols-2">
        <Block title={t("groups.leases")}>
          {tenant.currentLeases.length === 0 ? (
            <p className="text-slate-600">{t("noLease")}</p>
          ) : (
            <ul className="flex flex-col gap-3">
              {tenant.currentLeases.map(({ id: leaseId, property, endDate }) => (
                <li key={leaseId} className="wrap-anywhere">
                  <Link href={`/properties/${property.id}`} className={linkStyle}>
                    <PropertyName property={property} />
                  </Link>
                  <p className="pt-1 text-sm text-slate-600">
                    <Parts parts={[property.building, property.city]} />
                  </p>
                  <p className="text-sm text-slate-600">
                    {t.rich("until", {
                      date: formatDate(endDate),
                      n: (chunks) => <bdi>{chunks}</bdi>,
                    })}
                  </p>
                  <Link href={`/leases/${leaseId}`} className={`${linkStyle} text-sm`}>
                    {t("openLease")}
                  </Link>
                </li>
              ))}
            </ul>
          )}
          <p className="flex flex-wrap gap-x-6 gap-y-2">
            {!tenant.archivedAt && (
              <Link
                href={{ pathname: "/leases/new", query: { tenantId: id } }}
                className={linkStyle}
              >
                {t("newLease")}
              </Link>
            )}
            {tenant.hasLeases && (
              <Link href={{ pathname: "/leases", query: { tenantId: id } }} className={linkStyle}>
                {t("allLeases")}
              </Link>
            )}
          </p>
        </Block>
        {tenant.hasLeases && (
          <Block title={t("groups.balance")}>
            <Balances balances={tenant.balances} />
            <p className="flex flex-wrap gap-x-6 gap-y-2">
              <Link
                href={{ pathname: "/payments/new", query: { tenantId: id } }}
                prefetch={false}
                className={linkStyle}
              >
                {t("recordPayment")}
              </Link>
              <Link href={{ pathname: "/payments", query: { tenantId: id } }} className={linkStyle}>
                {t("allPayments")}
              </Link>
            </p>
          </Block>
        )}
        <Block title={t("groups.contact")}>
          <Facts
            facts={[
              [t("fields.phone"), phoneLink(tenant.phone)],
              [
                t("fields.email"),
                tenant.email && (
                  <a href={`mailto:${tenant.email}`} className={linkStyle}>
                    {tenant.email}
                  </a>
                ),
              ],
            ]}
          />
        </Block>
        <Block title={t("groups.identity")}>
          <Facts
            empty={t("noIdentity")}
            facts={[
              [
                t("fields.nationality"),
                tenant.nationality && countryName(tenant.nationality, locale as Locale),
              ],
              [t("fields.idDocumentType"), tenant.idDocumentType && idTypes(tenant.idDocumentType)],
              [t("fields.idDocumentNumber"), tenant.idDocumentNumber],
            ]}
          />
        </Block>
        <Block title={t("groups.emergency")}>
          <Facts
            empty={t("noEmergency")}
            facts={[
              [t("fields.emergencyContactName"), tenant.emergencyContactName],
              [t("fields.emergencyContactPhone"), phoneLink(tenant.emergencyContactPhone)],
            ]}
          />
        </Block>
      </div>

      <Suspense fallback={<Loading height="h-40" label={t("loading")} />}>
        <IdCopies tenantId={id} />
      </Suspense>

      {!tenant.archivedAt && (
        <details className="self-start">
          <summary className="cursor-pointer py-2 text-slate-700">{t("archive.open")}</summary>
          <div className="flex max-w-md flex-col gap-4 pt-3">
            <p className="text-slate-700">{t("archive.text")}</p>
            <ActionForm action={archiveTenant.bind(null, id)} submit={t("archive.confirm")} />
          </div>
        </details>
      )}
      {!tenant.hasLeases && (
        <details className="self-start">
          <summary className="cursor-pointer py-2 text-red-700">{t("delete.open")}</summary>
          <div className="flex max-w-md flex-col gap-4 pt-3">
            <p className="text-slate-700">{t("delete.text")}</p>
            <ActionForm
              action={deleteTenant.bind(null, id)}
              submit={t("delete.confirm")}
              tone="danger"
            />
          </div>
        </details>
      )}
    </div>
  );
}
