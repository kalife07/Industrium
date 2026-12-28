import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";

import { LoadError } from "@/components/ui/block";
import { Pages } from "@/components/ui/pages";
import { buttonStyle, cardStyle, linkStyle } from "@/components/ui/styles";
import { Link } from "@/i18n/navigation";
import { apiGet, attempt } from "@/lib/api";
import {
  type Building,
  buildingLink,
  chosen,
  type PropertyFilters,
} from "@/lib/properties/options";

import { BuildingCard, PropertyCard } from "./card";

/** Everything the landlord has. A building with several units is one entry. */
export async function PropertyList({
  filters,
  locale,
}: {
  filters: PropertyFilters;
  locale: Locale;
}) {
  const list = await attempt(apiGet("/api/v1/property-groups", { query: filters }));
  if (!list) return <LoadError />;

  const t = await getTranslations({ locale, namespace: "properties" });
  const query = chosen(filters);
  if (list.meta.total === 0) {
    return (
      <div className={`${cardStyle} flex flex-col items-start gap-4`}>
        <p className="text-slate-700">{t(Object.keys(query).length ? "noResults" : "none")}</p>
        {Object.keys(query).length ? (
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
      <p className="text-sm text-slate-600">{t("count", { count: list.meta.total })}</p>
      <Cards>
        {list.data.map(({ building, property }) => {
          if (building) {
            const key = [building.name, building.caza, building.city].join("|");
            return <BuildingCard key={key} building={building} filters={filters} />;
          }
          return property && <PropertyCard key={property.id} property={property} />;
        })}
      </Cards>
      <Pages meta={list.meta} pathname="/properties" query={query} />
    </>
  );
}

export async function UnitList({
  building,
  filters,
  locale,
}: {
  building: Building;
  filters: PropertyFilters;
  locale: Locale;
}) {
  const { name, caza, city } = building;
  const list = await attempt(
    apiGet("/api/v1/properties", { query: { ...filters, building: name, caza, city } }),
  );
  if (!list) return <LoadError />;

  const t = await getTranslations({ locale, namespace: "properties" });
  const query = chosen({ ...filters, caza: undefined });
  const isFiltered = Object.keys(query).length > 0;
  return (
    <>
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-2 text-sm">
        <p className="text-slate-600">
          {t(isFiltered ? "building.matching" : "building.units", { count: list.meta.total })}
        </p>
        {isFiltered && (
          <Link href={buildingLink(building)} className={linkStyle}>
            {t("building.showAll")}
          </Link>
        )}
      </div>
      <Cards>
        {list.data.map((property) => (
          <PropertyCard key={property.id} property={property} inBuilding />
        ))}
      </Cards>
      <Pages
        meta={list.meta}
        pathname="/properties/building"
        query={{ ...query, name, caza, city }}
      />
    </>
  );
}

function Cards({ children }: { children: React.ReactNode[] }) {
  return (
    <ul className="grid gap-4 md:grid-cols-2">
      {children.map((card, index) => (
        <li key={index} className="min-w-0">
          {card}
        </li>
      ))}
    </ul>
  );
}
