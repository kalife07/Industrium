import { useTranslations } from "next-intl";

import type { Schemas } from "@/lib/api";

const COLORS: Record<Schemas["LeaseStatus"], string> = {
  DRAFT: "bg-blue-100 text-blue-950",
  ACTIVE: "bg-emerald-100 text-emerald-950",
  ENDED: "bg-slate-200 text-slate-900",
  TERMINATED: "bg-slate-200 text-slate-900",
  CANCELLED: "bg-slate-200 text-slate-900",
};

export function LeaseStatusBadge({ status }: { status: Schemas["LeaseStatus"] }) {
  const t = useTranslations("leaseStatus");
  return (
    <span className={`shrink-0 rounded-full px-3 py-1 text-sm font-medium ${COLORS[status]}`}>
      {t(status)}
    </span>
  );
}
