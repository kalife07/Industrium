import { describe, expect, it } from "vitest";

import { buildingLink, readBuilding, readFilters } from "./options";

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

describe("buildings", () => {
  const cedar = { name: "Cedar & Sons", caza: "METN", city: "Dbayeh" } as const;

  it("are found again from their link, with the filters", () => {
    const { query } = buildingLink(cedar, { status: "VACANT", page: 2 });
    expect(readBuilding(query)).toEqual(cedar);
    expect(readFilters(query)).toEqual({ status: "VACANT", caza: "METN", page: 1 });
  });

  it.each([{}, { ...cedar, name: "" }, { ...cedar, caza: "PARIS" }, { ...cedar, city: ["a"] }])(
    "are not guessed from %j",
    (query) => {
      expect(readBuilding(query)).toBeNull();
    },
  );
});
