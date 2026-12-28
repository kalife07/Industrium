import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";

import { TenantForm } from "@/components/tenants/tenant-form";
import { PageTitle } from "@/components/ui/page-title";
import { linkStyle } from "@/components/ui/styles";
import { Link } from "@/i18n/navigation";
import { apiGet, orNotFound } from "@/lib/api";
import { requireAccount } from "@/lib/auth/account";

export default async function EditTenantPage({ params }: PageProps<"/[locale]/tenants/[id]/edit">) {
  await requireAccount("landlord");
  const { id, locale } = await params;
  const tenant = await orNotFound(
    apiGet("/api/v1/tenants/{tenant_id}", { values: { tenant_id: id } }),
  );
  const t = await getTranslations("tenants");
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-5">
      <Link href={`/tenants/${id}`} className={`${linkStyle} self-start`}>
        {t("cancel")}
      </Link>
      <PageTitle title={t("edit")} />
      <TenantForm tenant={tenant} locale={locale as Locale} />
    </div>
  );
}
