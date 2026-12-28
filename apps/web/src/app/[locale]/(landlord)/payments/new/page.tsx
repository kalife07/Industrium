import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";

import { ChooseLease, NewPayment, payableLeases } from "@/components/payments/new-payment";
import { Parts, PropertyName } from "@/components/properties/place";
import { PageTitle } from "@/components/ui/page-title";
import { linkStyle } from "@/components/ui/styles";
import { Link, redirect } from "@/i18n/navigation";
import { apiGet, orNotFound } from "@/lib/api";
import { requireAccount } from "@/lib/auth/account";
import { canBePaid, readId } from "@/lib/leases/options";

export default async function NewPaymentPage({
  params,
  searchParams,
}: PageProps<"/[locale]/payments/new">) {
  await requireAccount("landlord");
  const locale = (await params).locale as Locale;
  const query = await searchParams;
  const t = await getTranslations("payments");
  let leaseId = readId(query.leaseId);
  if (!leaseId) {
    const tenantId = readId(query.tenantId);
    const leases = await payableLeases(tenantId);
    if (tenantId && leases.length === 1) leaseId = leases[0]?.id;
    if (!leaseId) {
      return (
        <div className="mx-auto flex max-w-3xl flex-col gap-5">
          <PageTitle title={t("add")} intro={t("chooseLease")} />
          <ChooseLease leases={leases} locale={locale} />
        </div>
      );
    }
  }
  // Kept in the address, so loading the page again and sending the form again is still the same
  // payment.
  const key = readId(query.key);
  if (!key) {
    const pathname = "/payments/new";
    return redirect({
      href: { pathname, query: { leaseId, key: crypto.randomUUID() } },
      locale,
    });
  }
  const lease = await orNotFound(
    apiGet("/api/v1/leases/{lease_id}", { values: { lease_id: leaseId } }),
  );
  if (!canBePaid(lease)) return redirect({ href: `/leases/${leaseId}`, locale });
  const { tenant, property } = lease;
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-5">
      <PageTitle title={t("add")} />
      <p className="wrap-anywhere">
        <Link href={`/leases/${leaseId}`} className={linkStyle}>
          <bdi>{tenant.fullName}</bdi>
        </Link>
        <span className="text-slate-600">
          {" · "}
          <PropertyName property={property} />
          {" · "}
          <Parts parts={[property.building, property.city]} />
        </span>
      </p>
      <NewPayment lease={lease} paymentKey={key} locale={locale} />
    </div>
  );
}
