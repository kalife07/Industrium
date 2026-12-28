import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";

import { PropertyForm } from "@/components/properties/property-form";
import { PageTitle } from "@/components/ui/page-title";
import { linkStyle } from "@/components/ui/styles";
import { Link } from "@/i18n/navigation";
import { apiGet, orNotFound } from "@/lib/api";
import { requireAccount } from "@/lib/auth/account";

export default async function EditPropertyPage({
  params,
}: PageProps<"/[locale]/properties/[id]/edit">) {
  await requireAccount("landlord");
  const { id, locale } = await params;
  const property = await orNotFound(
    apiGet("/api/v1/properties/{property_id}", { values: { property_id: id } }),
  );
  const t = await getTranslations("properties");
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-5">
      <Link href={`/properties/${id}`} className={`${linkStyle} self-start`}>
        {t("cancel")}
      </Link>
      <PageTitle
        title={t("edit")}
        intro={property.currentLease ? t("statusFromLease") : undefined}
      />
      <PropertyForm property={property} locale={locale as Locale} />
    </div>
  );
}
