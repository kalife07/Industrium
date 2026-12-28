import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";

import { PropertyForm } from "@/components/properties/property-form";
import { PageTitle } from "@/components/ui/page-title";
import { requireAccount } from "@/lib/auth/account";

export default async function NewPropertyPage({ params }: PageProps<"/[locale]/properties/new">) {
  await requireAccount("landlord");
  const locale = (await params).locale as Locale;
  const t = await getTranslations("properties");
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-5">
      <PageTitle title={t("add")} intro={t("addIntro")} />
      <PropertyForm locale={locale} />
    </div>
  );
}
