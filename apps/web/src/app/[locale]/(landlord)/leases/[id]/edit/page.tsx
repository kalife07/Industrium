import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";

import { LeaseForm } from "@/components/leases/lease-form";
import { PageTitle } from "@/components/ui/page-title";
import { linkStyle } from "@/components/ui/styles";
import { Link, redirect } from "@/i18n/navigation";
import { apiGet, orNotFound } from "@/lib/api";
import { requireAccount } from "@/lib/auth/account";

export default async function EditLeasePage({ params }: PageProps<"/[locale]/leases/[id]/edit">) {
  await requireAccount("landlord");
  const { id, locale } = await params;
  const lease = await orNotFound(apiGet("/api/v1/leases/{lease_id}", { values: { lease_id: id } }));
  if (lease.status !== "DRAFT") redirect({ href: `/leases/${id}`, locale: locale as Locale });
  const t = await getTranslations("leases");
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-5">
      <Link href={`/leases/${id}`} className={`${linkStyle} self-start`}>
        {t("cancel")}
      </Link>
      <PageTitle title={t("edit")} />
      <LeaseForm lease={lease} locale={locale as Locale} />
    </div>
  );
}
