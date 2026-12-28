import { useTranslations } from "next-intl";

import { Link } from "@/i18n/navigation";
import type { Schemas } from "@/lib/api";

import { linkStyle } from "./styles";

/** Previous and next. Hidden when everything fits on one page. */
export function Pages({
  meta: { page, pageSize, total },
  pathname,
  query,
}: {
  meta: Schemas["PageMeta"];
  pathname: string;
  query: Record<string, string | number | undefined>;
}) {
  const t = useTranslations("pages");
  const last = Math.max(1, Math.ceil(total / pageSize));
  if (last === 1 && page === 1) return null;
  const link = (to: number, label: string) => (
    <Link href={{ pathname, query: { ...query, page: to } }} className={linkStyle}>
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
