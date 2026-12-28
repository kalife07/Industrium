import { describe, expect, it } from "vitest";

import { chosenLeases, possibleActions, readLeaseFilters } from "./options";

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

describe("possible actions", () => {
  const lease = {
    status: "ACTIVE",
    startDate: "2026-06-01",
    endDate: "2027-05-31",
    protectedEndDate: "2029-05-31",
  } as const;
  const on = (day: string, change = {}) => possibleActions({ ...lease, ...change }, day);

  it("ends early before the last day, and normally from then on", () => {
    expect(on("2027-05-30")).toMatchObject({ canEnd: false, canTerminate: true });
    expect(on("2027-05-31")).toMatchObject({ canEnd: true, canTerminate: false });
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
