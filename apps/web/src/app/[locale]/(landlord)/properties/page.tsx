import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";

import { Filters } from "@/components/properties/filters";
import { PropertyList } from "@/components/properties/list";
import { Loading } from "@/components/ui/block";
import { buttonStyle } from "@/components/ui/styles";
import { Link } from "@/i18n/navigation";
import { requireAccount } from "@/lib/auth/account";
import { readFilters } from "@/lib/properties/options";

export default async function PropertiesPage({
  params,
  searchParams,
}: PageProps<"/[locale]/properties">) {
  await requireAccount("landlord");
  const locale = (await params).locale as Locale;
  const filters = readFilters(await searchParams);
  const t = await getTranslations("properties");
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">{t("title")}</h1>
        <Link href="/properties/new" className={buttonStyle}>
          {t("add")}
        </Link>
      </div>
      <Filters filters={filters} />
      <Suspense
        key={JSON.stringify(filters)}
        fallback={<Loading height="h-64" label={t("loading")} />}
      >
        <PropertyList filters={filters} locale={locale} />
      </Suspense>
    </div>
  );
}
