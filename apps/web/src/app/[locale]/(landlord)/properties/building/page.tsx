import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { UnitList } from "@/components/properties/list";
import { Parts } from "@/components/properties/place";
import { Loading } from "@/components/ui/block";
import { buttonStyle, linkStyle } from "@/components/ui/styles";
import { Link } from "@/i18n/navigation";
import { requireAccount } from "@/lib/auth/account";
import { readBuilding, readFilters } from "@/lib/properties/options";

/** The units of one building. It is known by its name, caza and city, not by an ID. */
export default async function BuildingPage({
  params,
  searchParams,
}: PageProps<"/[locale]/properties/building">) {
  await requireAccount("landlord");
  const locale = (await params).locale as Locale;
  const query = await searchParams;
  const building = readBuilding(query);
  if (!building) notFound();
  const filters = readFilters(query);

  const t = await getTranslations("properties");
  const caza = (await getTranslations("caza"))(building.caza);
  const { name, city } = building;
  return (
    <div className="flex flex-col gap-5">
      <Link href="/properties" className={`${linkStyle} self-start`}>
        {t("back")}
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex min-w-0 flex-col gap-2">
          <h1 className="text-2xl font-semibold wrap-anywhere">
            <bdi>{name}</bdi>
          </h1>
          <p className="wrap-anywhere text-slate-600">
            <Parts parts={[city, caza !== city && caza]} />
          </p>
        </div>
        <Link
          href={{ pathname: "/properties/new", query: { name, caza: building.caza, city } }}
          className={buttonStyle}
        >
          {t("building.addUnit")}
        </Link>
      </div>
      <Suspense
        key={JSON.stringify(filters)}
        fallback={<Loading height="h-64" label={t("loading")} />}
      >
        <UnitList building={building} filters={filters} locale={locale} />
      </Suspense>
    </div>
  );
}
