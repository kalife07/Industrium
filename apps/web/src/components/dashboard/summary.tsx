import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";

import { buttonStyle, cardStyle, linkStyle } from "@/components/ui/styles";
import { Link } from "@/i18n/navigation";
import { apiGet, attempt, type Schemas } from "@/lib/api";
import { formatDate, formatPercent, formatRate } from "@/lib/format";
import { datesOf, type Period, todayInBeirut } from "@/lib/period";

import { LoadError } from "@/components/ui/block";
import { Money } from "./money";

type RentKey = "expected" | "collected" | "outstanding" | "overdue";
const isZero = (amount: string) => /^[0.]+$/.test(amount);

export async function Summary({ period, locale }: { period: Period; locale: Locale }) {
  const summary = await attempt(
    apiGet("/api/v1/dashboard/summary", { query: datesOf(period, todayInBeirut()) }),
  );
  if (!summary) return <LoadError />;

  const t = await getTranslations("dashboard");
  const { occupancy, combinedUsd, exchangeRate, leases, tickets, rent } = summary;
  const units = occupancy.rented + occupancy.vacant + occupancy.underRenovation;
  // Isolated one by one, so the first day comes first in Arabic too.
  const dates = (
    <>
      <bdi>{formatDate(summary.fromDate)}</bdi> – <bdi>{formatDate(summary.toDate)}</bdi>
    </>
  );
  const rate = exchangeRate && formatRate(exchangeRate.rate, locale);

  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm text-slate-600">
        {exchangeRate && rate
          ? t.rich("rate", {
              rate,
              date: formatDate(exchangeRate.effectiveDate),
              n: (chunks) => <bdi className="font-medium text-slate-900">{chunks}</bdi>,
            })
          : t("noRate")}{" "}
        <Link href="/settings" className={linkStyle}>
          {t(rate ? "changeRate" : "setRate")}
        </Link>
      </p>
      {units === 0 && (
        <div className="flex flex-col items-start gap-4 rounded-xl border border-blue-200 bg-blue-50 p-5 text-blue-950">
          <p>{t("empty")}</p>
          <Link href="/properties/new" className={buttonStyle}>
            {t("addProperty")}
          </Link>
        </div>
      )}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Tile label={t("collected")} note={dates}>
          <Amounts rent={rent} main="collected" />
          <Row label={t("expected")}>
            <Amounts rent={rent} main="expected" small />
          </Row>
          <Row label={t("collectedUsd")}>
            <Money amount={combinedUsd.collected} currency="USD" />
          </Row>
        </Tile>
        <Tile label={t("outstanding")} note={t("asOfToday")}>
          <Amounts rent={rent} main="outstanding" />
          <Row label={t("overdue")}>
            <Amounts rent={rent} main="overdue" small />
          </Row>
          <Row label={rate ? t("totalUsd", { rate }) : t("totalUsdNoRate")}>
            {combinedUsd.outstanding === null ? (
              "—"
            ) : (
              <Money amount={combinedUsd.outstanding} currency="USD" />
            )}
          </Row>
        </Tile>
        <Tile label={t("occupancy")} note={t("asOfToday")}>
          <Figure>
            {occupancy.rate === null ? "—" : <bdi>{formatPercent(occupancy.rate, locale)}</bdi>}
          </Figure>
          <Row label={t("rented")}>{occupancy.rented}</Row>
          <Row label={t("vacant")}>{occupancy.vacant}</Row>
          <Row label={t("underRenovation")}>{occupancy.underRenovation}</Row>
        </Tile>
        <Tile label={t("toDo")} note={t("asOfToday")}>
          <Row label={t("ticketsOpen")}>{tickets.open}</Row>
          <Row label={t("ticketsInProgress")}>{tickets.inProgress}</Row>
          <Row label={t("leasesPastEnd")}>{leases.pastEnd}</Row>
          <Row label={t("leasesEnding")}>{leases.endingWithin90Days}</Row>
        </Tile>
      </div>
    </div>
  );
}

function Tile({
  label,
  note,
  children,
}: {
  label: string;
  note: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <section className={`${cardStyle} flex min-w-0 flex-col gap-3`}>
      <div>
        <h2 className="font-semibold">{label}</h2>
        <p className="text-sm text-slate-600">{note}</p>
      </div>
      {children}
    </section>
  );
}

function Figure({ children }: { children: React.ReactNode }) {
  return <p className="text-2xl font-semibold">{children}</p>;
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-3 text-sm">
      <span className="text-slate-600">{label}</span>
      <span className="text-end font-medium">{children}</span>
    </div>
  );
}

/** USD and LBP on their own lines, never added. LBP is left out when there is none. */
function Amounts({
  rent,
  main,
  small = false,
}: {
  rent: Schemas["RentTotals"][];
  main: RentKey;
  small?: boolean;
}) {
  const shown = rent.filter((row) => row.currency === "USD" || !isZero(row[main]));
  const lines = shown.map((row) => (
    <span key={row.currency} className="block">
      <Money amount={row[main]} currency={row.currency} />
    </span>
  ));
  return small ? <>{lines}</> : <Figure>{lines}</Figure>;
}
