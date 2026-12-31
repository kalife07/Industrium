import { useTranslations } from "next-intl";

import type { Schemas } from "@/lib/api";

type Property = Schemas["PropertyOut"];

/** Parts of a line, each isolated so Arabic and Latin names keep their order. */
export function Parts({ parts }: { parts: (string | null | false)[] }) {
  return parts
    .filter((part) => part)
    .map((part, index) => (
      <span key={index}>
        {index > 0 && " · "}
        <bdi>{part}</bdi>
      </span>
    ));
}

/** "A1 · Apartment", or only the type when the landlord gave no code. */
export function PropertyName({ property }: { property: Pick<Property, "reference" | "type"> }) {
  const t = useTranslations("propertyType");
  return <Parts parts={[property.reference, t(property.type)]} />;
}

/** `inBuilding`: under the building's own heading, which already gives its name, city and caza. */
export function PropertyPlace({
  property,
  inBuilding = false,
}: {
  property: Pick<Property, "building" | "floor" | "neighborhood" | "city" | "caza">;
  inBuilding?: boolean;
}) {
  const t = useTranslations("properties");
  const caza = useTranslations("caza")(property.caza);
  return (
    <Parts
      parts={[
        !inBuilding && property.building,
        property.floor && t("floorNumber", { floor: property.floor }),
        property.neighborhood,
        !inBuilding && property.city,
        !inBuilding && caza !== property.city && caza,
      ]}
    />
  );
}
