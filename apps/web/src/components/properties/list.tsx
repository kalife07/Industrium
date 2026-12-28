import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";

import { LoadError } from "@/components/ui/block";
import { buttonStyle, cardStyle, linkStyle } from "@/components/ui/styles";
import { Link } from "@/i18n/navigation";
import { apiGet, attempt } from "@/lib/api";
import type { PropertyFilters } from "@/lib/properties/options";

import { PropertyName, PropertyPlace } from "./place";
import { StatusBadge } from "./status-badge";

export async function PropertyList({
  filters,
  locale,
}: {
  filters: PropertyFilters;
  locale: Locale;
}) {
  const list = await attempt(apiGet("/api/v1/properties", { query: filters }));
  if (!list) return <LoadError />;

  const t = await getTranslations({ locale, namespace: "properties" });
  const { page, pageSize, total } = list.meta;
  const chosen = { ...filters, page: undefined };
  const isFiltered = Object.values(chosen).some(Boolean);

  if (total === 0) {
    return (
      <div className={`${cardStyle} flex flex-col items-start gap-4`}>
        <p className="text-slate-700">{t(isFiltered ? "noResults" : "none")}</p>
        {isFiltered ? (
          <Link href="/properties" className={linkStyle}>
            {t("filters.clear")}
          </Link>
        ) : (
          <Link href="/properties/new" className={buttonStyle}>
            {t("add")}
          </Link>
        )}
      </div>
    );
  }

  return (
    <>
      <p className="text-sm text-slate-600">{t("count", { count: total })}</p>
      <ul className="grid gap-4 md:grid-cols-2">
        {list.data.map((property) => (
          <li key={property.id} className="min-w-0">
            <Link
              href={`/properties/${property.id}`}
              className={`${cardStyle} flex h-full flex-col gap-2 hover:border-blue-700 focus-visible:outline-2 focus-visible:outline-blue-700`}
            >
              <span className="flex items-start justify-between gap-3">
                <span className="min-w-0 font-semibold wrap-anywhere">
                  <PropertyName property={property} />
                </span>
                <StatusBadge status={property.status} />
              </span>
              <span className="text-sm wrap-anywhere text-slate-600">
                <PropertyPlace property={property} />
              </span>
              {property.currentLease && (
                <span className="text-sm wrap-anywhere">
                  {t("tenant")} <bdi>{property.currentLease.tenantName}</bdi>
                </span>
              )}
            </Link>
          </li>
        ))}
      </ul>
      <Pages page={page} last={Math.max(1, Math.ceil(total / pageSize))} chosen={chosen} />
    </>
  );
}

async function Pages({
  page,
  last,
  chosen,
}: {
  page: number;
  last: number;
  chosen: Record<string, string | undefined>;
}) {
  if (last === 1 && page === 1) return null;
  const t = await getTranslations("pages");
  const query = Object.fromEntries(Object.entries(chosen).filter(([, value]) => value));
  const link = (to: number, label: string) => (
    <Link href={{ pathname: "/properties", query: { ...query, page: to } }} className={linkStyle}>
      {label}
    </Link>
  );
  return (
    <nav aria-label={t("label")} className="flex items-center justify-between gap-4">
      <span>{page > 1 && link(Math.min(page - 1, last), t("previous"))}</span>
      <span className="text-sm text-slate-600">{t("position", { page, last })}</span>
      <span>{page < last && link(page + 1, t("next"))}</span>
    </nav>
  );
}
