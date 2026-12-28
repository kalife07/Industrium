import type { Page } from "@playwright/test";

import { expect, expectNoSidewaysScroll, newAgency, test } from "./fixtures";
import type en from "../messages/en.json";

/** The first day of a month, counted from this one, plus some days. */
function day(months: number, days = 0): string {
  const now = new Date();
  const date = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() + months, 1 + days));
  return date.toISOString().slice(0, 10);
}
const shown = (date: string) => date.split("-").reverse().join("/");

/** A new agency with one tenant, whose lease of $500 a month started last month. */
async function newLease(page: Page, language: "ar" | "en", text: typeof en) {
  await newAgency(page, language, text);
  const { leases, properties, tenants } = text;
  const main = page.getByRole("main");
  const field = (label: string) => main.getByLabel(label, { exact: true });
  const save = (name: string) => main.getByRole("button", { name, exact: true }).click();
  const title = main.getByRole("heading", { level: 1 });
  await page.goto(`/${language}/tenants/new`);
  await field(tenants.fields.fullName).fill("Payment Tester");
  await field(tenants.fields.phone).fill("70 123 456");
  await save(tenants.save);
  await expect(title).toHaveText("Payment Tester");
  await page.goto(`/${language}/properties/new`);
  await field(properties.fields.type).selectOption("APARTMENT");
  await field(properties.fields.caza).selectOption("METN");
  await field(properties.fields.city).fill("Dbayeh");
  await field(properties.fields.reference).fill("P1");
  await save(properties.save);
  await main.getByRole("link", { name: properties.lease.new }).click();
  await field(leases.fields.tenantId).selectOption({ index: 1 });
  await field(leases.fields.isSeasonal).selectOption("no");
  await field(leases.fields.startDate).fill(day(-1));
  await field(leases.fields.endDate).fill(day(2, -1));
  await field(leases.fields.rentAmount).fill("500");
  await field(leases.fields.currency).selectOption("USD");
  await field(leases.fields.paymentFrequency).selectOption("MONTHLY");
  await field(leases.fields.signedOn).fill(day(-1));
  await save(leases.save);
  await expect(title).toHaveText("Payment Tester");
  await save(leases.activate.submit);
  await expect(main.getByText(text.leaseStatus.ACTIVE, { exact: true })).toBeVisible();
}

test("sets a rate, takes payments in both currencies, and cancels one", async ({
  page,
  language,
  text,
}) => {
  test.slow(); // from a new agency to a printed receipt
  await newLease(page, language, text);
  const { payments, settings, paymentMethod, leases } = text;
  const { fields, check, problems } = payments;
  const main = page.getByRole("main");
  const field = (label: string) => main.getByLabel(label, { exact: true });
  const button = (name: string) => main.getByRole("button", { name, exact: true });
  const title = main.getByRole("heading", { level: 1 });
  const receipt = (number: number) => payments.receiptNumber.replace("{number}", String(number));
  const goTo = (name: string) =>
    page.getByRole("navigation").getByRole("link", { name, exact: true }).click();
  const leaseAddress = page.url();

  // The agency's details, which every receipt shows, and the exchange rate.
  await goTo(text.navigation.dashboard);
  await main.getByRole("link", { name: text.dashboard.setRate }).click();
  await field(settings.agency.nameAr).fill("مكتب الاختبار");
  await field(settings.agency.address).fill("Dbayeh");
  await button(settings.save).click();
  await expect(main.getByText(settings.saved, { exact: true })).toBeVisible();
  await expect(field(settings.agency.nameAr)).toHaveValue("مكتب الاختبار");
  await field(settings.rate.rate).fill("٨٩٬٥٠٠");
  await button(settings.rate.submit).click();
  await expect(main.getByRole("cell", { name: "89,500" })).toBeVisible();
  await field(settings.rate.rate).fill("8950");
  await button(settings.rate.submit).click();
  await expect(main.getByLabel(settings.rate.confirm)).toBeFocused();
  await expect(main.getByRole("cell", { name: "8,950", exact: true })).toHaveCount(0);
  await expectNoSidewaysScroll(page);

  // 50 million LBP for rent in USD: what it pays is shown before anything is saved.
  await goTo(text.navigation.payments);
  await main.getByRole("link", { name: payments.add }).first().click();
  await field(fields.leaseId).selectOption({ index: 1 });
  await button(payments.continue).click();
  await expect(field(fields.exchangeRate)).toBeHidden();
  await field(fields.currency).selectOption("LBP");
  await expect(field(fields.exchangeRate)).toHaveValue("89500");
  await field(fields.exchangeRate).fill("895000");
  await button(check.open).click();
  await expect(field(fields.amount)).toBeFocused();
  await expect(field(fields.method)).toHaveAttribute("aria-invalid", "true");
  await field(fields.amount).fill("50,000,000");
  await field(fields.method).selectOption("CASH");
  await button(check.open).click();
  await expect(main.getByLabel(settings.rate.confirm)).toBeFocused();
  await field(fields.exchangeRate).fill("89500");
  await button(check.open).click();
  await expect(main.getByText(check.title)).toBeFocused();
  const row = (date: string) => main.getByRole("row").filter({ hasText: shown(date) });
  await expect(row(day(-1))).toContainText("44,750,000");
  await expect(row(day(0))).toContainText("$58.66");
  await expect(row(day(0))).toContainText("$441.34");
  await expectNoSidewaysScroll(page);
  await button(check.change).click();
  await expect(field(fields.amount)).toHaveValue("50,000,000");
  await field(fields.reference).fill("A-17");
  await button(check.open).click();
  await button(check.record).click();
  await expect(title).toHaveText(receipt(1));
  await expect(main.getByText("A-17")).toBeVisible();
  await expect(row(day(0))).toContainText("$58.66");
  await expectNoSidewaysScroll(page);

  // The receipt is a real PDF with the Arabic font in it.
  const link = main.getByRole("link", { name: payments.openReceipt });
  const file = await page.request.get((await link.getAttribute("href")) ?? "");
  expect(file.headers()["content-type"]).toBe("application/pdf");
  expect((await file.body()).toString("latin1")).toContain("Amiri");

  // More than all the rent. Loading the page again keeps it the same payment.
  await page.goto(leaseAddress);
  await expect(main.getByText(leases.cancelLease.open)).toHaveCount(0);
  await main.getByRole("link", { name: payments.add }).click();
  await expect(page).toHaveURL(/key=/);
  const address = page.url();
  await page.reload();
  expect(page.url()).toBe(address);
  await field(fields.amount).fill("1000");
  await field(fields.method).selectOption("BANK_TRANSFER");
  await button(check.open).click();
  await expect(main.getByText("$58.66")).toHaveCount(1);
  await button(check.record).click();
  await expect(title).toHaveText(receipt(2));
  await expect(main.getByText("$58.66")).toHaveCount(1); // paid in advance
  await field(fields.leaseId).selectOption({ index: 1 });
  await button(payments.useCredit.submit).click();
  await expect(main.getByText(problems.nothingOwed)).toBeVisible();

  // The same form sent again changes nothing, and with other values it is refused.
  const send = async (amount: string) => {
    await page.goto(address);
    await field(fields.amount).fill(amount);
    await field(fields.method).selectOption("BANK_TRANSFER");
    await button(check.open).click();
    await button(check.record).click();
  };
  await send("1000");
  await expect(title).toHaveText(receipt(2));
  await send("999");
  await expect(main.getByText(problems.formUsed)).toBeVisible();

  // A cancelled payment: its rent is owed again, and the money paid in advance can pay it.
  await goTo(text.navigation.payments);
  await expect(main.getByRole("listitem")).toHaveCount(2);
  await main.getByRole("link", { name: receipt(1) }).click();
  await main.getByText(payments.void.open).click();
  await button(payments.void.submit).click();
  await expect(field(fields.reason)).toBeFocused();
  await field(fields.reason).fill("Entered twice");
  await button(payments.void.submit).click();
  await expect(main.getByText(payments.voided, { exact: true })).toBeVisible();
  await expect(main.getByText(payments.void.open)).toHaveCount(0);
  await goTo(text.navigation.payments);
  await main.getByRole("link", { name: receipt(2) }).click();
  await field(fields.leaseId).selectOption({ index: 1 });
  await button(payments.useCredit.submit).click();
  await expect(row(day(-1))).toContainText("$58.66");
  await expect(main.getByText(payments.useCredit.title)).toHaveCount(0);

  await main.getByRole("link", { name: "Payment Tester" }).click();
  await main.getByRole("link", { name: text.tenants.allPayments }).click();
  await expect(main.getByText(payments.ofTenant)).toBeVisible();
  await expect(main.getByText(paymentMethod.CASH)).toBeVisible();
  await main.getByRole("link", { name: text.dashboard.period["last-month"] }).click();
  await expect(main.getByText(payments.noResults)).toBeVisible();
});
