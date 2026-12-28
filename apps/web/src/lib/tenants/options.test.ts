import { describe, expect, it } from "vitest";

import { chosenTenants, COUNTRIES, countryOptions, readTenantFilters } from "./options";

describe("countries", () => {
  it.each(["ar", "fr", "en"] as const)("all have a name in %s, with Lebanon first", (locale) => {
    const options = countryOptions(locale);
    expect(options).toHaveLength(249);
    expect(new Set(COUNTRIES).size).toBe(249);
    expect(options[0]?.value).toBe("LB");
    expect(options.filter(({ value, label }) => value === label)).toEqual([]);
  });
});

describe("tenant filters", () => {
  it("are read from the address and written back", () => {
    const query = { q: " karim ", archived: "true", page: "2" };
    expect(readTenantFilters(query)).toEqual({ q: "karim", archived: true, page: 2 });
    expect(chosenTenants(readTenantFilters(query))).toEqual({ q: "karim", archived: "true" });
  });

  it.each([{}, { q: " ", archived: "yes", page: "-1" }, { q: ["a"], archived: ["true"] }])(
    "leave out %j",
    (query) => {
      expect(readTenantFilters(query)).toEqual({ q: undefined, archived: false, page: 1 });
      expect(chosenTenants(readTenantFilters(query))).toEqual({});
    },
  );
});
