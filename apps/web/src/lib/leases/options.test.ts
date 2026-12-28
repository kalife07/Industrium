import { describe, expect, it } from "vitest";

import { chosenLeases, freePeriods, possibleActions, readLeaseFilters } from "./options";

const ID = "0b9f3c52-7c0e-4a55-9a40-0c2b7a1f6d11";

describe("lease filters", () => {
  it("are read from the address and written back", () => {
    const query = { status: "ACTIVE", propertyId: ID, tenantId: ID, page: "3" };
    expect(readLeaseFilters(query)).toEqual({ ...query, page: 3 });
    expect(chosenLeases(readLeaseFilters(query))).toEqual({
      status: "ACTIVE",
      propertyId: ID,
      tenantId: ID,
    });
  });

  it.each([{}, { status: "OPEN", propertyId: "1", tenantId: [ID], page: "x" }])(
    "leave out %j",
    (query) => {
      expect(chosenLeases(readLeaseFilters(query))).toEqual({});
      expect(readLeaseFilters(query).page).toBe(1);
    },
  );
});

describe("free periods", () => {
  const charges = ["01", "02", "03", "04"].map((month, index) => ({
    sequence: index + 1,
    periodStart: `2027-${month}-01`,
    periodEnd: `2027-${month}-28`,
    dueDate: `2027-${month}-01`,
    amount: "500.00",
  }));
  const free = (customRents: [string, string][], finalPeriodAmount: string | null = null) =>
    freePeriods(
      {
        customRents: customRents.map(([startDate, endDate]) => ({
          startDate,
          endDate,
          amount: "1.00",
        })),
        finalPeriodAmount,
      },
      charges,
    ).map(({ sequence }) => sequence);

  it("leave out those with a rent of their own and a shorter last one", () => {
    expect(free([])).toEqual([1, 2, 3, 4]);
    expect(free([["2027-02-01", "2027-03-28"]])).toEqual([1, 4]);
    expect(free([["2027-01-01", "2027-01-28"]], "200.00")).toEqual([2, 3]);
  });
});

describe("possible actions", () => {
  const lease = {
    status: "ACTIVE",
    startDate: "2026-06-01",
    endDate: "2027-05-31",
    protectedEndDate: "2029-05-31",
    hasPayments: false,
  } as const;
  const on = (day: string, change = {}) => possibleActions({ ...lease, ...change }, day);

  it("ends early before the last day, and normally from then on", () => {
    expect(on("2027-05-30")).toMatchObject({ canEnd: false, canTerminate: true });
    expect(on("2027-05-31")).toMatchObject({ canEnd: true, canTerminate: false });
  });

  it("can't be cancelled once a payment is recorded", () => {
    expect(on("2026-07-01").canCancel).toBe(true);
    expect(on("2026-07-01", { hasPayments: true }).canCancel).toBe(false);
  });

  it("can only be cancelled before it starts", () => {
    const actions = { canEnd: false, canTerminate: false, canCancel: true };
    expect(on("2026-05-31")).toMatchObject(actions);
    expect(on("2026-07-01", { status: "DRAFT" })).toMatchObject(actions);
  });

  it("asks for confirmation while the tenant is protected", () => {
    expect(on("2029-05-30").isProtected).toBe(true);
    expect(on("2029-05-31").isProtected).toBe(false);
    expect(on("2026-07-01", { protectedEndDate: null }).isProtected).toBe(false);
  });

  it.each(["ENDED", "TERMINATED", "CANCELLED"])("leaves nothing to do when %s", (status) => {
    const none = { canEnd: false, canTerminate: false, canCancel: false };
    expect(on("2027-06-01", { status })).toMatchObject(none);
  });
});
