import { describe, expect, it } from "vitest";

import { isDate, nextDay } from "./dates";

describe("isDate", () => {
  it("accepts real days only", () => {
    expect(["2026-01-31", "2028-02-29"].every(isDate)).toBe(true);
    expect(["", "2026-02-30", "2027-02-29", "31/01/2026", "2026-1-1"].some(isDate)).toBe(false);
  });
});

describe("nextDay", () => {
  it.each([
    ["2026-12-31", "2027-01-01"],
    ["2028-02-28", "2028-02-29"],
    ["2026-03-28", "2026-03-29"], // the clocks change in Lebanon
  ])("after %s", (date, expected) => {
    expect(nextDay(date)).toBe(expected);
  });
});
