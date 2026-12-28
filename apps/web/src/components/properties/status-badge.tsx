import { useTranslations } from "next-intl";

import type { Schemas } from "@/lib/api";

const COLORS: Record<Schemas["PropertyStatus"], string> = {
  RENTED: "bg-emerald-100 text-emerald-950",
  VACANT: "bg-blue-100 text-blue-950",
  UNDER_RENOVATION: "bg-amber-100 text-amber-950",
};

export function StatusBadge({ status }: { status: Schemas["PropertyStatus"] }) {
  const t = useTranslations("propertyStatus");
  return (
    <span className={`shrink-0 rounded-full px-3 py-1 text-sm font-medium ${COLORS[status]}`}>
      {t(status)}
    </span>
  );
}
