import { useTranslations } from "next-intl";
import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";

import { Money } from "@/components/dashboard/money";
import { LoadError } from "@/components/ui/block";
import { Pages } from "@/components/ui/pages";
import { cardLinkStyle, cardStyle, linkStyle } from "@/components/ui/styles";
import { Link } from "@/i18n/navigation";
import { apiGet, attempt, type Schemas } from "@/lib/api";
import { BILLS, type UtilityFilters } from "@/lib/utilities/options";

import { UtilityName, UtilityPlace } from "./name";

export async function UtilityList({
  filters,
  locale,
}: {
  filters: UtilityFilters;
  locale: Locale;
}) {
  const list = await attempt(apiGet("/api/v1/utilities", { query: filters }));
  if (!list) return <LoadError />;

  const t = await getTranslations({ locale, namespace: "utilities" });
  if (list.meta.total === 0) {
    return (
      <div className={`${cardStyle} flex flex-col items-start gap-4`}>
        <p className="text-slate-700">{t(filters.q ? "noResults" : "none")}</p>
        {filters.q && (
          <Link href="/utilities" className={linkStyle}>
            {t("clear")}
          </Link>
        )}
      </div>
    );
  }
  return (
    <>
      <p className="text-sm text-slate-600">{t("count", { count: list.meta.total })}</p>
      <ul className="grid gap-4 md:grid-cols-2">
        {list.data.map((utility) => (
          <li key={utility.id} className="min-w-0">
            <UtilityCard utility={utility} />
          </li>
        ))}
      </ul>
      <Pages meta={list.meta} pathname="/utilities" query={{ q: filters.q }} />
    </>
  );
}

function UtilityCard({ utility }: { utility: Schemas["UtilityOut"] }) {
  const t = useTranslations("utilities");
  const known = BILLS.flatMap((name) => {
    const bill = utility[name];
    return bill ? [{ name, ...bill }] : [];
  });
  return (
    <Link href={`/utilities/${utility.id}`} className={cardLinkStyle}>
      <span className="font-semibold wrap-anywhere">
        <UtilityName utility={utility} />
      </span>
      <span className="text-sm wrap-anywhere text-slate-600">
        <UtilityPlace utility={utility} />
      </span>
      {known.length === 0 ? (
        <span className="text-sm text-slate-600">{t("noAmounts")}</span>
      ) : (
        <span className="flex flex-wrap gap-x-5 gap-y-1 text-sm">
          {known.map(({ name, amount, currency }) => (
            <span key={name}>
              {t(`bills.${name}`)}{" "}
              <span className="font-medium">
                <Money amount={amount} currency={currency} />
              </span>
            </span>
          ))}
        </span>
      )}
    </Link>
  );
}
