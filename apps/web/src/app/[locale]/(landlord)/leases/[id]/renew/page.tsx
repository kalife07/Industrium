import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";

import { RenewalForm } from "@/components/leases/lease-form";
import { PageTitle } from "@/components/ui/page-title";
import { linkStyle } from "@/components/ui/styles";
import { Link, redirect } from "@/i18n/navigation";
import { apiGet, orNotFound } from "@/lib/api";
import { requireAccount } from "@/lib/auth/account";

export default async function RenewLeasePage({ params }: PageProps<"/[locale]/leases/[id]/renew">) {
  await requireAccount("landlord");
  const { id, locale } = await params;
  const lease = await orNotFound(apiGet("/api/v1/leases/{lease_id}", { values: { lease_id: id } }));
  if (lease.renewalLeaseId) {
    redirect({ href: `/leases/${lease.renewalLeaseId}`, locale: locale as Locale });
  }
  const t = await getTranslations("leases");
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-5">
      <Link href={`/leases/${id}`} className={`${linkStyle} self-start`}>
        {t("cancel")}
      </Link>
      <PageTitle title={t("renew.title")} intro={t("renew.intro")} />
      {lease.customRents.length > 0 && (
        <p className="rounded-xl bg-amber-100 p-5 text-amber-950">{t("customRents.notCopied")}</p>
      )}
      <RenewalForm lease={lease} />
    </div>
  );
}
