import { describe, expect, it } from "vitest";

import { toE164 } from "./phone";

describe("toE164", () => {
  it.each([
    ["03/123 456", "+9613123456"],
    ["70 123 456", "+96170123456"],
    ["(01) 234-567", "+9611234567"],
    ["+961 70 123 456", "+96170123456"],
    ["00961 70 123 456", "+96170123456"],
    ["+33 6 12 34 56 78", "+33612345678"],
  ])("%s → %s", (input, expected) => {
    expect(toE164(input)).toBe(expected);
  });

  it.each(["", "abc", "12", "+0123456789", "70 123 456 ext 5"])("refuses %j", (input) => {
    expect(toE164(input)).toBeNull();
  });
});
