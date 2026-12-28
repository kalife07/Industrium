import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";

import { Money } from "@/components/dashboard/money";
import { UseCredit, VoidPayment, WhatItPaid } from "@/components/payments/details";
import { VoidedBadge } from "@/components/payments/list";
import { Parts, PropertyName } from "@/components/properties/place";
import { Block, Loading } from "@/components/ui/block";
import { Facts } from "@/components/ui/facts";
import { linkStyle, quietButtonStyle } from "@/components/ui/styles";
import { getPathname, Link } from "@/i18n/navigation";
import { apiGet, orNotFound } from "@/lib/api";
import { requireAccount } from "@/lib/auth/account";
import { formatDate, formatRate } from "@/lib/format";
import { todayInBeirut } from "@/lib/period";

export default async function PaymentPage({
  params,
  searchParams,
}: PageProps<"/[locale]/payments/[id]">) {
  await requireAccount("landlord");
  const { id, locale: language } = await params;
  const locale = language as Locale;
  const payment = await orNotFound(
    apiGet("/api/v1/payments/{payment_id}", { values: { payment_id: id } }),
  );
  const t = await getTranslations("payments");
  const methods = await getTranslations("paymentMethod");
  const { tenant, lease, voidedAt, creditAmount } = payment;
  const hasCredit = creditAmount !== null && /[1-9]/.test(creditAmount);
  return (
    <div className="flex flex-col gap-5">
      <Link href="/payments" className={`${linkStyle} self-start`}>
        {t("back")}
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex min-w-0 flex-col gap-2">
          <h1 className="text-2xl font-semibold">
            {t("receiptNumber", { number: String(payment.receiptNumber) })}
          </h1>
          <p className="wrap-anywhere">
            <Link href={`/tenants/${tenant.id}`} className={linkStyle}>
              <bdi>{tenant.fullName}</bdi>
            </Link>
          </p>
          <p className="wrap-anywhere">
            <Link href={`/leases/${lease.id}`} className={linkStyle}>
              <PropertyName property={lease.property} />
            </Link>
            <span className="text-slate-600">
              {" · "}
              <Parts parts={[lease.property.building, lease.property.city]} />
            </span>
          </p>
          {voidedAt && <VoidedBadge />}
        </div>
        {/* Not a <Link>: it would be opened in advance. */}
        <a
          href={getPathname({ href: `/payments/${id}/receipt`, locale })}
          target="_blank"
          rel="noreferrer"
          className={quietButtonStyle}
        >
          {t("openReceipt")}
        </a>
      </div>
      {(await searchParams).receipt === "unavailable" && (
        <p role="alert" className="rounded-lg bg-red-50 p-4 text-red-900">
          {t("problems.receipt")}
        </p>
      )}

      <div className="grid items-start gap-5 lg:grid-cols-2">
        <Block title={t("details")}>
          <Facts
            facts={[
              [
                t("fields.amount"),
                <Money key="amount" amount={payment.amount} currency={payment.currency} />,
              ],
              [t("fields.method"), methods(payment.method)],
              [t("fields.receivedOn"), formatDate(payment.receivedOn)],
              [t("fields.reference"), payment.reference],
              [
                t("fields.exchangeRate"),
                payment.exchangeRate && formatRate(payment.exchangeRate, locale),
              ],
              [t("fields.voidedOn"), voidedAt && formatDate(todayInBeirut(new Date(voidedAt)))],
              [t("fields.reason"), payment.voidReason],
            ]}
          />
        </Block>
        <WhatItPaid payment={payment} />
        {hasCredit && (
          <Suspense fallback={<Loading height="h-40" label={t("loading")} />}>
            <UseCredit payment={payment} locale={locale} />
          </Suspense>
        )}
      </div>

      {!voidedAt && <VoidPayment paymentId={id} />}
    </div>
  );
}
