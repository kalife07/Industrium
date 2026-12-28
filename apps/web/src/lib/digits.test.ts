import { describe, expect, it } from "vitest";

import { toAmountText, toDecimalText, toRateText, westernDigits, withoutZeros } from "./digits";

describe("westernDigits", () => {
  it("turns Arabic and Persian digits into 0-9", () => {
    expect(westernDigits("٠١٢٣٤٥٦٧٨٩ ۰۱۲۳۴۵۶۷۸۹ A1")).toBe("0123456789 0123456789 A1");
  });
});

describe("toAmountText", () => {
  it.each([
    ["500", "500"],
    ["500.5", "500.5"],
    ["1250,50", "1250.50"],
    ["1,200", "1200"],
    ["1.200", "1200"],
    ["45,000,000", "45000000"],
    ["45 000 000", "45000000"],
    ["٤٥٬٠٠٠٬٠٠٠", "45000000"],
    ["١٬٢٥٠٫٥٠", "1250.50"],
    ["1,200.50", "1200.50"],
    ["1.200,5", "1200.5"],
  ])("reads %s", (input, expected) => {
    expect(toAmountText(input)).toBe(expected);
  });

  it.each(["", "abc", "-5", "1,20,000", "0,500", "1,2345", "1,200,50", "1.200.50", "1,200,5000"])(
    "refuses %s",
    (input) => {
      expect(toAmountText(input)).toBeNull();
    },
  );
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

describe("exchange rates", () => {
  it.each([
    ["89,500", "89500"],
    ["٨٩٬٥٠٠", "89500"],
    ["89500.1234", "89500.1234"],
    ["89500٫1234", "89500.1234"],
  ])("reads %s", (input, expected) => {
    expect(toRateText(input)).toBe(expected);
  });

  it.each(["", "-1", "89500.12345", "1,5,0"])("refuses %s", (input) => {
    expect(toRateText(input)).toBeNull();
  });
});

describe("withoutZeros", () => {
  it.each([
    ["45000000.00", "45000000"],
    ["89500.0000", "89500"],
    ["89500.5000", "89500.50"],
    ["1250.50", "1250.50"],
    ["1250", "1250"],
  ])("shortens %s to %s", (number, expected) => {
    expect(withoutZeros(number)).toBe(expected);
  });
});
