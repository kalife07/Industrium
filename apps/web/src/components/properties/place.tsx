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
export function PropertyName({ property }: { property: Property }) {
  const t = useTranslations("propertyType");
  return <Parts parts={[property.reference, t(property.type)]} />;
}

export function PropertyPlace({ property }: { property: Property }) {
  const t = useTranslations("properties");
  const caza = useTranslations("caza")(property.caza);
  return (
    <Parts
      parts={[
        property.building,
        property.floor && t("floorNumber", { floor: property.floor }),
        property.neighborhood,
        property.city,
        caza !== property.city && caza,
      ]}
    />
  );
}
