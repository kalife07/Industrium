import { describe, expect, it } from "vitest";

import { readFilters } from "./options";

describe("readFilters", () => {
  it("reads valid filters", () => {
    expect(
      readFilters({ q: " Cedar ", status: "VACANT", type: "OFFICE", caza: "METN", page: "3" }),
    ).toEqual({ q: "Cedar", status: "VACANT", type: "OFFICE", caza: "METN", page: 3 });
  });

  it.each([
    {},
    { q: "", status: "", type: "", caza: "" },
    { q: ["a", "b"], status: "SOLD", type: "toString", caza: "PARIS", page: "0" },
    { page: "1.5" },
    { page: "x" },
  ])("leaves out %j", (query) => {
    expect(readFilters(query)).toEqual({ page: 1 });
  });
});
