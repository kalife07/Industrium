import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";

import { LeaseForm } from "@/components/leases/lease-form";
import { PageTitle } from "@/components/ui/page-title";
import { requireAccount } from "@/lib/auth/account";
import { readId } from "@/lib/leases/options";

export default async function NewLeasePage({
  params,
  searchParams,
}: PageProps<"/[locale]/leases/new">) {
  await requireAccount("landlord");
  const locale = (await params).locale as Locale;
  const query = await searchParams;
  const t = await getTranslations("leases");
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-5">
      <PageTitle title={t("add")} intro={t("addIntro")} />
      <LeaseForm
        locale={locale}
        values={{ propertyId: readId(query.propertyId), tenantId: readId(query.tenantId) }}
      />
    </div>
  );
}
