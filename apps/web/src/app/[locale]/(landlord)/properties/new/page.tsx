import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";

import { PropertyForm } from "@/components/properties/property-form";
import { PageTitle } from "@/components/ui/page-title";
import { requireAccount } from "@/lib/auth/account";
import { readBuilding } from "@/lib/properties/options";

export default async function NewPropertyPage({
  params,
  searchParams,
}: PageProps<"/[locale]/properties/new">) {
  await requireAccount("landlord");
  const locale = (await params).locale as Locale;
  const building = readBuilding(await searchParams);
  const t = await getTranslations("properties");
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-5">
      <PageTitle title={t(building ? "building.addUnit" : "add")} intro={t("addIntro")} />
      <PropertyForm building={building} locale={locale} />
    </div>
  );
}
