import { describe, expect, it } from "vitest";

import { directionOf, routing } from "./routing";

describe("routing", () => {
  it("opens in Arabic by default", () => {
    expect(routing.defaultLocale).toBe("ar");
  });

  it("is right-to-left only in Arabic", () => {
    expect(routing.locales.map((locale) => [locale, directionOf(locale)])).toEqual([
      ["ar", "rtl"],
      ["fr", "ltr"],
      ["en", "ltr"],
    ]);
  });
});
