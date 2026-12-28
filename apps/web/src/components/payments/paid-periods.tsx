import type { PaidPeriod } from "@/lib/payments/options";

export type PeriodLabels = { period: string; paid: string; stillOwed: string };

/** The rent a payment pays. The names come from outside, because a client component uses it too. */
export function PaidPeriods({ periods, labels }: { periods: PaidPeriod[]; labels: PeriodLabels }) {
  const showsOwed = periods.some(({ stillOwed }) => stillOwed);
  return (
    <table className="w-full text-start">
      <thead className="text-sm text-slate-600">
        <tr>
          <th className="pb-2 text-start font-medium">{labels.period}</th>
          <th className="pb-2 text-end font-medium">{labels.paid}</th>
          {showsOwed && <th className="ps-3 pb-2 text-end font-medium">{labels.stillOwed}</th>}
        </tr>
      </thead>
      <tbody className="divide-y divide-slate-200">
        {periods.map(({ start, end, paid, converted, stillOwed }, index) => (
          <tr key={index} className="align-top">
            <td className="py-2.5">
              <span className="block">
                <bdi>{start}</bdi>
              </span>
              <span className="block text-sm text-slate-600">
                <bdi>{end}</bdi>
              </span>
            </td>
            <td className="py-2.5 ps-3 text-end">
              <span className="block whitespace-nowrap">
                <bdi>{paid}</bdi>
              </span>
              {converted && (
                <span className="block text-sm whitespace-nowrap text-slate-600">
                  <bdi>{converted}</bdi>
                </span>
              )}
            </td>
            {showsOwed && (
              <td className="py-2.5 ps-3 text-end">
                <bdi className="whitespace-nowrap">{stillOwed}</bdi>
              </td>
            )}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
