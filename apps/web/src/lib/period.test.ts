import { describe, expect, it } from "vitest";

import { datesOf, readPeriod, todayInBeirut } from "./period";

describe("periods", () => {
  it.each([
    ["this-month", "2026-12-28", "2026-12-01", "2026-12-31"],
    ["last-month", "2027-01-15", "2026-12-01", "2026-12-31"],
    ["last-3-months", "2027-01-31", "2026-11-01", "2027-01-31"],
    ["this-month", "2028-02-10", "2028-02-01", "2028-02-29"],
    ["this-year", "2026-06-15", "2026-01-01", "2026-12-31"],
  ] as const)("%s on %s", (period, today, from, to) => {
    expect(datesOf(period, today)).toEqual({ from, to });
  });

  it("falls back to this month for anything unknown", () => {
    expect([undefined, "x", ["last-month"]].map(readPeriod)).toEqual(Array(3).fill("this-month"));
  });

  it("uses the day in Beirut, not in UTC", () => {
    expect(todayInBeirut(new Date("2026-12-31T21:59:00Z"))).toBe("2026-12-31");
    expect(todayInBeirut(new Date("2026-12-31T22:00:00Z"))).toBe("2027-01-01");
  });
});
