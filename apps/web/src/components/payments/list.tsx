import { useLocale, useTranslations } from "next-intl";
import { getTranslations } from "next-intl/server";

import { Money } from "@/components/dashboard/money";
import { Parts, PropertyName } from "@/components/properties/place";
import { Block, LoadError } from "@/components/ui/block";
import { Pages } from "@/components/ui/pages";
import { buttonStyle, cardLinkStyle, cardStyle, linkStyle } from "@/components/ui/styles";
import { Link } from "@/i18n/navigation";
import { apiGet, attempt, type Schemas } from "@/lib/api";
import { formatDate, formatMoney } from "@/lib/format";
import { canBePaid } from "@/lib/leases/options";
import { chosenPayments, type PaymentFilters, toPaymentQuery } from "@/lib/payments/options";
import { todayInBeirut } from "@/lib/period";

type Payment = Schemas["PaymentOut"];

export async function PaymentList({ filters }: { filters: PaymentFilters }) {
  const list = await attempt(
    apiGet("/api/v1/payments", { query: toPaymentQuery(filters, todayInBeirut()) }),
  );
  if (!list) return <LoadError />;

  const t = await getTranslations("payments");
  const query = chosenPayments(filters);
  if (list.meta.total === 0) {
    const isFiltered = Object.keys(query).length > 0;
    return (
      <div className={`${cardStyle} flex flex-col items-start gap-4`}>
        <p className="text-slate-700">{t(isFiltered ? "noResults" : "none")}</p>
        {isFiltered ? (
          <Link href="/payments" className={linkStyle}>
            {t("clear")}
          </Link>
        ) : (
          <Link href="/payments/new" prefetch={false} className={buttonStyle}>
            {t("add")}
          </Link>
        )}
      </div>
    );
  }
  return (
    <>
      <p className="text-sm text-slate-600">{t("count", { count: list.meta.total })}</p>
      <ul className="grid gap-4 md:grid-cols-2">
        {list.data.map((payment) => (
          <li key={payment.id} className="min-w-0">
            <PaymentCard payment={payment} />
          </li>
        ))}
      </ul>
      <Pages meta={list.meta} pathname="/payments" query={query} />
    </>
  );
}

function PaymentCard({ payment }: { payment: Payment }) {
  const { tenant, lease } = payment;
  return (
    <Link href={`/payments/${payment.id}`} className={cardLinkStyle}>
      <span className="flex items-start justify-between gap-3">
        <span className="min-w-0 font-semibold wrap-anywhere">
          <bdi>{tenant.fullName}</bdi>
        </span>
        <Amount payment={payment} />
      </span>
      <span className="text-sm wrap-anywhere text-slate-600">
        <PropertyName property={lease.property} />
        {" · "}
        <Parts parts={[lease.property.building, lease.property.city]} />
      </span>
      <Summary payment={payment} />
    </Link>
  );
}

function Amount({ payment: { amount, currency, voidedAt } }: { payment: Payment }) {
  return (
    <span className={`shrink-0 font-semibold ${voidedAt ? "text-slate-500 line-through" : ""}`}>
      <Money amount={amount} currency={currency} />
    </span>
  );
}

/** "28/12/2026 · Cash · Receipt 12", and what is special about it. */
function Summary({ payment }: { payment: Payment }) {
  const t = useTranslations("payments");
  const methods = useTranslations("paymentMethod");
  const locale = useLocale();
  const { receivedOn, method, receiptNumber, creditAmount, currency, voidedAt } = payment;
  return (
    <>
      <span className="text-sm">
        <Parts
          parts={[
            formatDate(receivedOn),
            methods(method),
            t("receiptNumber", { number: String(receiptNumber) }),
          ]}
        />
      </span>
      {voidedAt && <VoidedBadge />}
      {creditAmount && /[1-9]/.test(creditAmount) && (
        <span className="self-start rounded bg-blue-100 px-2 py-0.5 text-sm text-blue-950">
          {t("inAdvance", {
            amount: `\u2068${formatMoney(creditAmount, currency, locale)}\u2069`,
          })}
        </span>
      )}
    </>
  );
}

export function VoidedBadge() {
  const t = useTranslations("payments");
  return (
    <span className="self-start rounded bg-red-100 px-2 py-0.5 text-sm font-medium text-red-900">
      {t("voided")}
    </span>
  );
}

const SHOWN = 5;

/** The latest payments, on the page of a lease. */
export async function LeasePayments({ lease }: { lease: Schemas["LeaseOut"] }) {
  const list = await attempt(
    apiGet("/api/v1/payments", { query: { leaseId: lease.id, pageSize: SHOWN } }),
  );
  if (!list) return <LoadError />;
  const t = await getTranslations("payments");
  return (
    <Block
      title={t("title")}
      aside={
        canBePaid(lease) && (
          <Link
            href={{ pathname: "/payments/new", query: { leaseId: lease.id } }}
            prefetch={false}
            className={linkStyle}
          >
            {t("add")}
          </Link>
        )
      }
    >
      {list.data.length === 0 ? (
        <p className="text-slate-600">{t("none")}</p>
      ) : (
        <ul className="divide-y divide-slate-200">
          {list.data.map((payment) => (
            <li key={payment.id}>
              <Link
                href={`/payments/${payment.id}`}
                className="flex flex-col gap-1 py-3 underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-blue-700"
              >
                <Amount payment={payment} />
                <Summary payment={payment} />
              </Link>
            </li>
          ))}
        </ul>
      )}
      {list.meta.total > SHOWN && (
        <Link
          href={{ pathname: "/payments", query: { leaseId: lease.id } }}
          className={`${linkStyle} self-start`}
        >
          {t("allOfLease", { count: list.meta.total })}
        </Link>
      )}
    </Block>
  );
}
