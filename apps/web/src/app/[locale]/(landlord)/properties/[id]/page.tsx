import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";

import {
  PropertyMaps,
  PropertyPhotos,
  TitleDeeds,
} from "@/components/documents/property-documents";
import { PropertyName, PropertyPlace } from "@/components/properties/place";
import { StatusBadge } from "@/components/properties/status-badge";
import { ActionForm } from "@/components/ui/action-form";
import { Block, Loading } from "@/components/ui/block";
import { Facts } from "@/components/ui/facts";
import { linkStyle, quietButtonStyle } from "@/components/ui/styles";
import { Link } from "@/i18n/navigation";
import { apiGet, orNotFound } from "@/lib/api";
import { requireAccount } from "@/lib/auth/account";
import { formatArea, formatDate } from "@/lib/format";
import { deleteProperty } from "@/lib/properties/actions";
import { buildingLink } from "@/lib/properties/options";

export default async function PropertyPage({ params }: PageProps<"/[locale]/properties/[id]">) {
  await requireAccount("landlord");
  const { id, locale } = await params;
  const property = await orNotFound(
    apiGet("/api/v1/properties/{property_id}", { values: { property_id: id } }),
  );
  const t = await getTranslations("properties");
  const { currentLease: lease } = property;
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap gap-x-6 gap-y-2">
        <Link href="/properties" className={linkStyle}>
          {t("back")}
        </Link>
        {property.building && (
          <Link href={buildingLink({ ...property, name: property.building })} className={linkStyle}>
            {t.rich("building.allUnits", {
              name: property.building,
              n: (chunks) => <bdi>{chunks}</bdi>,
            })}
          </Link>
        )}
      </div>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex min-w-0 flex-col gap-2">
          <h1 className="text-2xl font-semibold wrap-anywhere">
            <PropertyName property={property} />
          </h1>
          <p className="wrap-anywhere text-slate-600">
            <PropertyPlace property={property} />
          </p>
          <div>
            <StatusBadge status={property.status} />
          </div>
        </div>
        <Link href={`/properties/${id}/edit`} className={quietButtonStyle}>
          {t("edit")}
        </Link>
      </div>

      <div className="grid items-start gap-5 lg:grid-cols-2">
        <Block title={t("groups.lease")}>
          <Facts
            empty={t("noLease")}
            facts={[
              [
                t("lease.tenant"),
                lease && (
                  <Link href={`/tenants/${lease.tenantId}`} className={linkStyle}>
                    {lease.tenantName}
                  </Link>
                ),
              ],
              [t("lease.endDate"), lease && formatDate(lease.endDate)],
            ]}
          />
          <p className="flex flex-wrap gap-x-6 gap-y-2">
            {lease ? (
              <Link href={`/leases/${lease.id}`} className={linkStyle}>
                {t("lease.open")}
              </Link>
            ) : (
              <Link
                href={{ pathname: "/leases/new", query: { propertyId: id } }}
                className={linkStyle}
              >
                {t("lease.new")}
              </Link>
            )}
            <Link href={{ pathname: "/leases", query: { propertyId: id } }} className={linkStyle}>
              {t("lease.history")}
            </Link>
          </p>
        </Block>
        <Block title={t("groups.details")}>
          <Facts
            facts={[
              [
                t("fields.areaM2"),
                property.areaM2 && formatArea(property.areaM2, locale as Locale),
              ],
              [t("fields.parkingSpaces"), String(property.parkingSpaces)],
              [t("fields.hasStorage"), t(property.hasStorage ? "yes" : "no")],
            ]}
          />
        </Block>
        <Block title={t("groups.owner")}>
          <Facts
            empty={t("noOwner")}
            facts={[
              [t("fields.ownerName"), property.ownerName],
              [t("fields.ownerNameAr"), property.ownerNameAr],
              [t("fields.ownerPhone"), property.ownerPhone],
            ]}
          />
        </Block>
        <Block title={t("groups.titleDeed")}>
          <Facts
            empty={t("noTitleDeed")}
            facts={[
              [t("fields.cadastralZone"), property.cadastralZone],
              [t("fields.parcelNumber"), property.parcelNumber],
              [t("fields.sectionNumber"), property.sectionNumber],
            ]}
          />
        </Block>
        {property.notes && (
          <Block title={t("groups.notes")}>
            <p dir="auto" className="wrap-anywhere whitespace-pre-line">
              {property.notes}
            </p>
          </Block>
        )}
      </div>

      <Suspense fallback={<Loading height="h-40" label={t("loading")} />}>
        <TitleDeeds propertyId={id} />
      </Suspense>
      <Suspense fallback={<Loading height="h-64" label={t("loading")} />}>
        <PropertyMaps propertyId={id} />
      </Suspense>
      <Suspense fallback={<Loading height="h-64" label={t("loading")} />}>
        <PropertyPhotos propertyId={id} />
      </Suspense>

      <details className="self-start">
        <summary className="cursor-pointer py-2 text-red-700">{t("delete.open")}</summary>
        <div className="flex max-w-md flex-col gap-4 pt-3">
          <p className="text-slate-700">{t("delete.text")}</p>
          <ActionForm
            action={deleteProperty.bind(null, id)}
            submit={t("delete.confirm")}
            tone="danger"
          />
        </div>
      </details>
    </div>
  );
}
