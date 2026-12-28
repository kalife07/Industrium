import { describe, expect, it } from "vitest";

import { formatDate, formatMoney, formatMonth, formatPercent, formatRate } from "./format";
import { axisMaximum } from "./scale";

const plain = (text: string) => text.replace(/[\u202f\u00a0]/g, " ").replace(/[\u200e\u200f]/g, "");

describe("money", () => {
  it.each([
    ["1300.00", "USD", "en", "$1,300.00"],
    ["1300.00", "USD", "ar", "$1,300.00"],
    ["1300.00", "USD", "fr", "1 300,00 $"],
    ["45000000.00", "LBP", "en", "45,000,000 LBP"],
    ["45000000.00", "LBP", "ar", "45,000,000 ل.ل."],
  ] as const)("%s %s in %s", (amount, currency, locale, expected) => {
    expect(plain(formatMoney(amount, currency, locale))).toBe(expected);
  });

  it("keeps every digit of an amount too large for a JS number", () => {
    expect(formatMoney("9007199254740993.00", "LBP", "en")).toBe("9,007,199,254,740,993 LBP");
  });

  it("shows a rate without needless decimals", () => {
    expect(formatRate("89500.0000", "en")).toBe("89,500");
    expect(formatRate("89500.2500", "en")).toBe("89,500.25");
  });
});

describe("dates and shares", () => {
  it("shows days first, and Lebanese month names", () => {
    expect(formatDate("2026-12-01")).toBe("01/12/2026");
    expect(formatMonth("2026-12", "ar")).toBe("كانون الأول 2026");
  });

  it("shows a share as a percentage", () => {
    expect(plain(formatPercent("0.86", "ar"))).toBe("86%");
  });
});

describe("axisMaximum", () => {
  it.each([
    [0, 0],
    [650, 1000],
    [8350, 10_000],
    [3800, 4000],
    [45_000_000, 50_000_000],
    [1000, 1000],
  ])("%d → %d", (highest, expected) => {
    expect(axisMaximum(highest)).toBe(expected);
  });
});
