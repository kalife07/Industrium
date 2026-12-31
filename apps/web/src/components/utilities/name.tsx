import { useTranslations } from "next-intl";

import { PropertyName, PropertyPlace } from "@/components/properties/place";
import type { Schemas } from "@/lib/api";

type Utility = Pick<Schemas["UtilityOut"], "name" | "property">;

export function UtilityName({ utility: { name, property } }: { utility: Utility }) {
  return property ? <PropertyName property={property} /> : <bdi>{name}</bdi>;
}

export function UtilityPlace({ utility: { property } }: { utility: Utility }) {
  const t = useTranslations("utilities");
  return property ? <PropertyPlace property={property} /> : t("byHand");
}
