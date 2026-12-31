import { describe, expect, it } from "vitest";

import { readBills } from "./options";

describe("readBills", () => {
  it("only counts the water and electricity bills that are ticked", () => {
    const values = {
      water: "on",
      waterAmount: "٢٬٥٠٠٬٠٠٠",
      waterCurrency: "LBP",
      electricity: "",
      electricityAmount: "40",
      electricityCurrency: "USD",
    };
    expect(readBills("utilities", values)).toEqual({
      bills: { water: { amount: "2500000", currency: "LBP" }, electricity: null },
      problems: {},
    });
  });

  it("asks for the amount of a bill that is ticked", () => {
    const values = { water: "on", waterAmount: "", waterCurrency: "USD" };
    expect(readBills("utilities", values).problems).toEqual({ waterAmount: "required" });
  });

  it("takes an empty tax or maintenance amount as none", () => {
    expect(readBills("tax", { taxAmount: "", taxCurrency: "USD" })).toEqual({
      bills: { tax: null },
      problems: {},
    });
  });

  it("refuses what isn't an amount or a currency", () => {
    const values = { maintenanceAmount: "a lot", maintenanceCurrency: "EUR" };
    expect(readBills("maintenance", values)).toEqual({
      bills: {},
      problems: { maintenanceAmount: "numberInvalid", maintenanceCurrency: "required" },
    });
  });
});
