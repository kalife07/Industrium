import { describe, expect, it } from "vitest";

import { toDecimalText, westernDigits } from "./digits";

describe("westernDigits", () => {
  it("turns Arabic and Persian digits into 0-9", () => {
    expect(westernDigits("٠١٢٣٤٥٦٧٨٩ ۰۱۲۳۴۵۶۷۸۹ A1")).toBe("0123456789 0123456789 A1");
  });
});

describe("toDecimalText", () => {
  it.each([
    ["140", "140"],
    [" 140.50 ", "140.50"],
    ["140,5", "140.5"],
    ["١٤٠٫٥", "140.5"],
    ["1 200", "1200"],
  ])("reads %s", (input, expected) => {
    expect(toDecimalText(input)).toBe(expected);
  });

  it.each(["1,200", "1.200", "1,200.50", "-5", "12 m²", "", "1e3"])("refuses %s", (input) => {
    expect(toDecimalText(input)).toBeNull();
  });
});
