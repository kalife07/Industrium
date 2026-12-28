import { useTranslations } from "next-intl";
import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";

import { Parts } from "@/components/properties/place";
import { LoadError } from "@/components/ui/block";
import { Pages } from "@/components/ui/pages";
import { buttonStyle, cardLinkStyle, cardStyle, linkStyle } from "@/components/ui/styles";
import { Link } from "@/i18n/navigation";
import { apiGet, attempt, type Schemas } from "@/lib/api";
import { chosenTenants, type TenantFilters } from "@/lib/tenants/options";

export async function TenantList({ filters, locale }: { filters: TenantFilters; locale: Locale }) {
  const list = await attempt(apiGet("/api/v1/tenants", { query: filters }));
  if (!list) return <LoadError />;

  const t = await getTranslations({ locale, namespace: "tenants" });
  if (list.meta.total === 0) {
    const empty = filters.q ? "noResults" : filters.archived ? "noArchived" : "none";
    return (
      <div className={`${cardStyle} flex flex-col items-start gap-4`}>
        <p className="text-slate-700">{t(empty)}</p>
        {empty === "noResults" && (
          <Link
            href={{ pathname: "/tenants", query: chosenTenants({ ...filters, q: undefined }) }}
            className={linkStyle}
          >
            {t("clear")}
          </Link>
        )}
        {empty === "none" && (
          <Link href="/tenants/new" className={buttonStyle}>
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
        {list.data.map((tenant) => (
          <li key={tenant.id} className="min-w-0">
            <TenantCard tenant={tenant} />
          </li>
        ))}
      </ul>
      <Pages meta={list.meta} pathname="/tenants" query={chosenTenants(filters)} />
    </>
  );
}

function TenantCard({ tenant }: { tenant: Schemas["TenantOut"] }) {
  const t = useTranslations("tenants");
  const types = useTranslations("propertyType");
  return (
    <Link href={`/tenants/${tenant.id}`} className={cardLinkStyle}>
      <span className="font-semibold wrap-anywhere">
        <Parts parts={[tenant.fullName, tenant.fullNameAr]} />
      </span>
      <span className="text-sm text-slate-600">
        <bdi>{tenant.phone}</bdi>
      </span>
      {tenant.currentLeases.length === 0 ? (
        <span className="text-sm text-slate-600">{t("noLease")}</span>
      ) : (
        tenant.currentLeases.map(({ id, property }) => (
          <span key={id} className="text-sm wrap-anywhere">
            <Parts
              parts={[property.reference, types(property.type), property.building, property.city]}
            />
          </span>
        ))
      )}
    </Link>
  );
}
