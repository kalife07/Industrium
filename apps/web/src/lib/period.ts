export const PERIODS = ["this-month", "last-month", "last-3-months", "this-year"] as const;
export type Period = (typeof PERIODS)[number];

export function readPeriod(value: unknown): Period {
  return PERIODS.find((period) => period === value) ?? "this-month";
}

/** Today in Beirut, as YYYY-MM-DD. */
export function todayInBeirut(now = new Date()): string {
  const parts = new Intl.DateTimeFormat("en", {
    timeZone: "Asia/Beirut",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(now);
  const part = (type: string) => parts.find((item) => item.type === type)?.value;
  return `${part("year")}-${part("month")}-${part("day")}`;
}

/** First and last day of the period, both included. Months are whole. */
export function datesOf(period: Period, today: string): { from: string; to: string } {
  const [year = 0, month = 0] = today.split("-").map(Number);
  // Day 0 is the last day of the month before.
  const day = (monthIndex: number, dayOfMonth: number) =>
    new Date(Date.UTC(year, monthIndex, dayOfMonth)).toISOString().slice(0, 10);
  switch (period) {
    case "this-month":
      return { from: day(month - 1, 1), to: day(month, 0) };
    case "last-month":
      return { from: day(month - 2, 1), to: day(month - 1, 0) };
    case "last-3-months":
      return { from: day(month - 3, 1), to: day(month, 0) };
    case "this-year":
      return { from: day(0, 1), to: day(12, 0) };
  }
}
