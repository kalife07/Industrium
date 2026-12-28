import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";

import { TenantForm } from "@/components/tenants/tenant-form";
import { PageTitle } from "@/components/ui/page-title";
import { requireAccount } from "@/lib/auth/account";

export default async function NewTenantPage({ params }: PageProps<"/[locale]/tenants/new">) {
  await requireAccount("landlord");
  const locale = (await params).locale as Locale;
  const t = await getTranslations("tenants");
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-5">
      <PageTitle title={t("add")} intro={t("addIntro")} />
      <TenantForm locale={locale} />
    </div>
  );
}
