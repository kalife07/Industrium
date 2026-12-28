import type { Locale } from "next-intl";
import { useLocale, useTranslations } from "next-intl";
import { getTranslations } from "next-intl/server";

import { Money } from "@/components/dashboard/money";
import { ActionForm } from "@/components/ui/action-form";
import { Block } from "@/components/ui/block";
import type { Field } from "@/components/ui/field";
import { Facts } from "@/components/ui/facts";
import type { Schemas } from "@/lib/api";
import { formatDate, formatMoney } from "@/lib/format";
import { applyCredit, voidPayment } from "@/lib/payments/actions";

import { leaseOptions, payableLeases } from "./new-payment";
import { PaidPeriods } from "./paid-periods";

type Payment = Schemas["PaymentOut"];

export function WhatItPaid({ payment }: { payment: Payment }) {
  const t = useTranslations("payments");
  const locale = useLocale();
  const { allocations, creditAmount, currency, voidedAt } = payment;
  return (
    <Block title={t("whatItPaid")}>
      {voidedAt && <p className="text-slate-700">{t("paidNothing")}</p>}
      {allocations.length > 0 ? (
        <PaidPeriods
          labels={{ period: t("period"), paid: t("paid"), stillOwed: t("stillOwed") }}
          periods={allocations.map((one) => ({
            start: formatDate(one.periodStart),
            end: formatDate(one.periodEnd),
            paid: formatMoney(one.amountInChargeCurrency, one.chargeCurrency, locale),
            converted:
              one.chargeCurrency === currency
                ? undefined
                : formatMoney(one.amountInPaymentCurrency, currency, locale),
          }))}
        />
      ) : (
        !voidedAt && <p className="text-slate-600">{t("noRentYet")}</p>
      )}
      {creditAmount && /[1-9]/.test(creditAmount) && (
        <Facts
          facts={[[t("credit"), <Money key="credit" amount={creditAmount} currency={currency} />]]}
        />
      )}
    </Block>
  );
}

/** What was paid in advance can pay any rent of the same tenant, such as after a renewal. */
export async function UseCredit({ payment, locale }: { payment: Payment; locale: Locale }) {
  const t = await getTranslations("payments");
  const leases = await payableLeases(payment.tenantId);
  const none = { value: "", label: (await getTranslations("form"))("choose") };
  const mayNeedRate =
    !payment.exchangeRate && leases.some(({ currency }) => currency !== payment.currency);
  const fields: Field[] = [
    {
      name: "leaseId",
      label: t("fields.leaseId"),
      type: "select",
      options: [none, ...(await leaseOptions(leases, locale, false))],
    },
  ];
  if (mayNeedRate) {
    fields.push({
      name: "exchangeRate",
      label: t("fields.exchangeRate"),
      type: "decimal",
      hint: t("hints.creditRate"),
    });
  }
  return (
    <Block title={t("useCredit.title")}>
      <p className="text-slate-700">{t("useCredit.text")}</p>
      <ActionForm
        action={applyCredit.bind(null, payment.id)}
        fields={fields}
        submit={t("useCredit.submit")}
      />
    </Block>
  );
}

export function VoidPayment({ paymentId }: { paymentId: string }) {
  const t = useTranslations("payments");
  return (
    <details>
      <summary className="cursor-pointer self-start py-2 text-red-700">{t("void.open")}</summary>
      <div className="flex max-w-md flex-col gap-4 pt-3 pb-5">
        <p className="text-slate-700">{t("void.text")}</p>
        <ActionForm
          action={voidPayment.bind(null, paymentId)}
          fields={[{ name: "reason", label: t("fields.reason"), type: "long" }]}
          submit={t("void.submit")}
          tone="danger"
        />
      </div>
    </details>
  );
}
