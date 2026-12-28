import { useTranslations } from "next-intl";

import { Money } from "@/components/dashboard/money";
import { Facts } from "@/components/ui/facts";
import type { Schemas } from "@/lib/api";

const isZero = (amount: string) => !/[1-9]/.test(amount);

/** USD and LBP stay apart: they are never added together. */
export function Balances({ balances }: { balances: Schemas["Balance"][] }) {
  const t = useTranslations("tenants.balance");
  const used = balances.filter(
    ({ outstanding, credit }) => !isZero(outstanding) || !isZero(credit),
  );
  if (used.length === 0) return <p className="text-slate-600">{t("nothing")}</p>;
  return used.map(({ currency, outstanding, overdue, credit }) => {
    const money = (amount: string) =>
      isZero(amount) ? null : <Money amount={amount} currency={currency} />;
    return (
      <Facts
        key={currency}
        facts={[
          [t("outstanding"), money(outstanding)],
          [t("overdue"), money(overdue)],
          [t("credit"), money(credit)],
        ]}
      />
    );
  });
}
