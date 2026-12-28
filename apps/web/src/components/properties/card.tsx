import { useTranslations } from "next-intl";

import { cardStyle } from "@/components/ui/styles";
import { Link } from "@/i18n/navigation";
import type { Schemas } from "@/lib/api";
import { buildingLink, type PropertyFilters } from "@/lib/properties/options";

import { Parts, PropertyName, PropertyPlace } from "./place";
import { StatusBadge } from "./status-badge";

const style = `${cardStyle} flex h-full flex-col gap-2 hover:border-blue-700 focus-visible:outline-2 focus-visible:outline-blue-700`;

export function PropertyCard({
  property,
  inBuilding,
}: {
  property: Schemas["PropertyOut"];
  inBuilding?: boolean;
}) {
  const t = useTranslations("properties");
  return (
    <Link href={`/properties/${property.id}`} className={style}>
      <span className="flex items-start justify-between gap-3">
        <span className="min-w-0 font-semibold wrap-anywhere">
          <PropertyName property={property} />
        </span>
        <StatusBadge status={property.status} />
      </span>
      <span className="text-sm wrap-anywhere text-slate-600 empty:hidden">
        <PropertyPlace property={property} inBuilding={inBuilding} />
      </span>
      {property.currentLease && (
        <span className="text-sm wrap-anywhere">
          {t("tenant")} <bdi>{property.currentLease.tenantName}</bdi>
        </span>
      )}
    </Link>
  );
}

/** Opens the units of the building, with the same filters. */
export function BuildingCard({
  building,
  filters,
}: {
  building: Schemas["BuildingSummary"];
  filters: PropertyFilters;
}) {
  const t = useTranslations("properties.building");
  const caza = useTranslations("caza")(building.caza);
  const { rented, vacant, underRenovation } = building;
  return (
    <Link href={buildingLink(building, filters)} className={style}>
      <span className="flex items-start justify-between gap-3">
        <span className="min-w-0 font-semibold wrap-anywhere">
          <bdi>{building.name}</bdi>
        </span>
        <span className="shrink-0 rounded-full bg-slate-200 px-3 py-1 text-sm font-medium">
          {t("units", { count: building.units })}
        </span>
      </span>
      <span className="text-sm wrap-anywhere text-slate-600">
        <Parts parts={[building.city, caza !== building.city && caza]} />
      </span>
      <span className="text-sm">
        <Parts
          parts={[
            rented > 0 && t("rented", { count: rented }),
            vacant > 0 && t("vacant", { count: vacant }),
            underRenovation > 0 && t("underRenovation", { count: underRenovation }),
          ]}
        />
      </span>
    </Link>
  );
}
