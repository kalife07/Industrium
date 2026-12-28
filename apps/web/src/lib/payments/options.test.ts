import { describe, expect, it } from "vitest";

import { chosenPayments, readPaymentFilters, toPaymentQuery } from "./options";

const ID = "0b9f3c52-7c0e-4a55-9a40-0c2b7a1f6d11";

describe("payment filters", () => {
  it("are read from the address, written back and sent as dates", () => {
    const query = { period: "last-month", leaseId: ID, tenantId: ID, page: "2" };
    const filters = readPaymentFilters(query);
    expect(filters).toEqual({ ...query, page: 2 });
    expect(chosenPayments(filters)).toEqual({ period: "last-month", leaseId: ID, tenantId: ID });
    expect(toPaymentQuery(filters, "2027-01-15")).toEqual({
      leaseId: ID,
      tenantId: ID,
      page: 2,
      receivedFrom: "2026-12-01",
      receivedTo: "2026-12-31",
    });
  });

  it.each([{}, { period: "x", leaseId: "1", tenantId: [ID], page: "0" }])(
    "leave out %j",
    (query) => {
      const filters = readPaymentFilters(query);
      expect(chosenPayments(filters)).toEqual({});
      expect(toPaymentQuery(filters, "2027-01-15")).toEqual({ page: 1 });
    },
  );
});
