import { DEMO, expect, expectNoSidewaysScroll, newAgency, signIn, test } from "./fixtures";

const PDF = Buffer.from("%PDF-1.7\n1 0 obj\n<<>>\nendobj\nstartxref\n9\n%%EOF\n");

/** The first day of a month, counted from this one, plus some days. */
function day(months: number, days = 0): string {
  const now = new Date();
  const date = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() + months, 1 + days));
  return date.toISOString().slice(0, 10);
}
const shown = (date: string) => date.split("-").reverse().join("/");

test("takes a lease from draft to contract, activation, renewal and an early end", async ({
  page,
  language,
  text,
}) => {
  test.slow(); // the whole life of a lease, from a new agency on
  await newAgency(page, language, text);
  const { leases, leaseStatus, properties, tenants } = text;
  const { fields, problems } = leases;
  const main = page.getByRole("main");
  const field = (label: string) => main.getByLabel(label, { exact: true });
  const heading = main.getByRole("heading", { level: 1 });
  const button = (name: string) => main.getByRole("button", { name, exact: true });
  const block = (name: string) =>
    main.locator("section").filter({ has: page.getByRole("heading", { name, exact: true }) });

  await page.getByRole("link", { name: text.navigation.leases, exact: true }).click();
  await main.getByRole("link", { name: leases.add }).first().click();
  await expect(main.getByText(leases.needBoth)).toBeVisible();
  await main.getByRole("link", { name: leases.addTenant }).click();
  await field(tenants.fields.fullName).fill("Lease Tester");
  await field(tenants.fields.phone).fill("70 123 456");
  await button(tenants.save).click();
  await expect(heading).toHaveText("Lease Tester");
  await page.goto(`/${language}/properties/new`);
  await field(properties.fields.type).selectOption("OFFICE");
  await field(properties.fields.caza).selectOption("METN");
  await field(properties.fields.city).fill("Dbayeh");
  await field(properties.fields.reference).fill("L1");
  await button(properties.save).click();

  // A draft. The property is already chosen, because the lease was started from its page.
  await main.getByRole("link", { name: properties.lease.new }).click();
  await expect(field(fields.propertyId)).not.toHaveValue("");
  await button(leases.save).click();
  await expect(field(fields.tenantId)).toBeFocused();
  await expect(field(fields.isSeasonal)).toHaveAttribute("aria-invalid", "true");
  await field(fields.tenantId).selectOption({ index: 1 });
  await field(fields.isSeasonal).selectOption("no");
  await field(fields.startDate).pressSequentially("1".repeat(12));
  await expect(field(fields.startDate)).toHaveValue("1111-11-11"); // never more than 4 digits
  await field(fields.startDate).fill(day(-2));
  await field(fields.endDate).fill(day(9, 14));
  await field(fields.rentAmount).fill("١٬٢٥٠");
  await field(fields.currency).selectOption("USD");
  await field(fields.paymentFrequency).selectOption("MONTHLY");
  await button(leases.save).click();
  await expect(
    main.getByText(
      problems.finalRequired.replace("{start}", shown(day(9))).replace("{end}", shown(day(9, 14))),
    ),
  ).toBeVisible();
  await expect(field(fields.isSeasonal)).toHaveValue("no"); // nothing to type again
  await field(fields.finalPeriodAmount).fill("600");
  await field(fields.notes).fill("Two keys\nمفتاح للمرآب");
  await button(leases.save).click();
  await expect(heading).toHaveText("Lease Tester");
  await expect(main.getByText(leaseStatus.DRAFT, { exact: true })).toBeVisible();
  await expect(block(leases.groups.notes)).toContainText("مفتاح للمرآب");
  const planned = block(leases.schedule.planned);
  await expect(planned.getByRole("row")).toHaveCount(13);
  await expect(planned).toContainText("$14,350.00");
  await expectNoSidewaysScroll(page);

  // Another rent for the first three periods, 750 more in all.
  const different = block(leases.customRents.title);
  await different.getByText(leases.customRents.open).click();
  const choose = async (from: string, until: string, amount: string) => {
    await field(leases.customRents.from).fill(from);
    await field(leases.customRents.until).fill(until);
    await field(leases.customRents.amount).fill(amount);
    await button(leases.customRents.submit).click();
  };
  await choose(day(0), day(0, -1), "1500");
  await expect(main.getByText(problems.rentUntilBeforeFrom)).toBeVisible();
  await expect(field(leases.customRents.amount)).toHaveValue("1500");
  await choose(day(-2, 4), day(1, -1), "1500");
  const nearestStart = problems.notPeriodStart.split("{dates}")[0] ?? "";
  await expect(main.getByText(nearestStart)).toContainText(shown(day(-2)));
  await expect(main.getByText(nearestStart)).toContainText(shown(day(-1)));
  await choose(day(-2), day(1, -1), "1500");
  await expect(different.getByRole("listitem")).toContainText("$1,500.00");
  await expect(planned).toContainText("$15,100.00");
  await expectNoSidewaysScroll(page);

  // The contract is a real PDF with the Arabic font in it.
  await field(leases.contract.languages).selectOption("AR_FR_ar");
  await button(leases.contract.create).click();
  const contract = main.getByRole("link", { name: leases.contract.open });
  await expect(contract).toBeVisible({ timeout: 30_000 });
  const file = await page.request.get((await contract.getAttribute("href")) ?? "");
  expect(file.headers()["content-type"]).toBe("application/pdf");
  const pdf = (await file.body()).toString("latin1");
  expect(pdf.startsWith("%PDF-")).toBe(true);
  expect(pdf).toContain("Amiri-Regular");

  // A contract with the old rent must not be used.
  await main.getByRole("link", { name: leases.edit, exact: true }).click();
  await expect(field(fields.rentAmount)).toHaveValue("1250");
  await field(fields.rentAmount).fill("1300");
  await field(fields.paymentFrequency).selectOption("QUARTERLY");
  await button(leases.save).click();
  await expect(main.getByText(problems.rentsDontFit)).toBeVisible();
  await field(fields.paymentFrequency).selectOption("MONTHLY");
  await button(leases.save).click();
  await expect(main.getByText(leases.contract.none)).toBeVisible();

  await field(fields.signedOn).fill(day(2));
  await field(fields.chargesFrom).fill(day(0));
  await button(leases.activate.submit).click();
  await expect(main.getByText(problems.inFuture)).toBeVisible();
  await expect(field(fields.chargesFrom)).toHaveValue(day(0));
  await field(fields.signedOn).fill(day(-2));
  await button(leases.activate.submit).click();
  await expect(main.getByText(leaseStatus.ACTIVE, { exact: true })).toBeVisible();
  const schedule = block(leases.schedule.title);
  await expect(schedule.getByRole("row")).toHaveCount(11); // without the two settled months
  await expect(schedule).toContainText("$1,300.00");
  await expect(schedule.getByText("$1,500.00")).toHaveCount(1); // the third of the three periods
  await expect(block(leases.groups.terms).getByRole("listitem")).toContainText("$1,500.00");
  await expect(main.getByText(shown(day(34, -1))).first()).toBeVisible(); // protected until

  await main
    .getByLabel(text.documents.addSignedLease)
    .setInputFiles({ name: "signed.pdf", mimeType: "application/pdf", buffer: PDF });
  await expect(main.getByRole("link", { name: "signed.pdf" })).toBeVisible();

  // The notes can still be changed, and the renewal below starts with them.
  const notes = block(leases.groups.notes);
  await notes.getByText(leases.notes.open).click();
  await expect(field(fields.notes)).toHaveValue("Two keys\nمفتاح للمرآب");
  await field(fields.notes).fill("Three keys");
  await button(leases.notes.submit).click();
  await expect(notes.getByRole("status")).toHaveText(leases.notes.saved);
  await expect(notes.getByRole("paragraph").filter({ hasText: "Three keys" })).toBeVisible();
  await expect(field(fields.notes)).toHaveValue("Three keys");

  // Another rent, agreed while the lease is active, for one month.
  const changes = block(leases.rentChange.title);
  await changes.getByText(leases.rentChange.open).click();
  await expect(field(leases.rentChange.from)).toHaveValue(day(1));
  await field(leases.rentChange.from).fill(day(0));
  await field(leases.rentChange.until).fill(day(3, -1));
  await field(leases.rentChange.amount).fill("1700");
  await field(leases.rentChange.agreedOn).fill(day(-1));
  await button(leases.rentChange.submit).click();
  await expect(main.getByText(problems.periodStarted)).toBeVisible();
  await field(leases.rentChange.from).fill(day(2));
  await button(leases.rentChange.submit).click();
  await expect(changes.getByRole("listitem")).toContainText("$1,700.00");
  await expect(schedule.getByText("$1,700.00")).toHaveCount(1);
  await expect(schedule.getByRole("row")).toHaveCount(11);
  await expectNoSidewaysScroll(page);

  // A renewal at a higher rent, which is then given up.
  await main.getByRole("link", { name: leases.renew.open, exact: true }).click();
  await expect(main.getByText(leases.customRents.notCopied)).toBeVisible();
  await expect(field(fields.startDate)).toHaveValue(day(9, 15));
  await expect(field(fields.notes)).toHaveValue("Three keys");
  await field(fields.endDate).fill(day(21, 14));
  await field(fields.rentAmount).fill("1800");
  await button(leases.renew.submit).click();
  await expect(main.getByText(leases.warnings.RENT_CHANGED_INSIDE_PROTECTED_PERIOD)).toBeVisible();
  await main.getByText(leases.cancelLease.openDraft).click();
  await field(fields.reason).fill("No agreement");
  await button(leases.cancelLease.submit).click();
  await expect(main.getByText(leaseStatus.CANCELLED, { exact: true })).toBeVisible();
  await main.getByRole("link", { name: leases.open, exact: true }).click();
  await expect(main.getByText(leaseStatus.ACTIVE, { exact: true })).toBeVisible();

  await main.getByText(leases.terminate.open).click();
  await field(leases.terminate.date).fill(day(-1));
  const ending = main.getByRole("group").filter({ hasText: leases.terminate.open });
  await ending.getByLabel(fields.reason, { exact: true }).fill("Moved abroad");
  await button(leases.terminate.submit).click();
  await expect(main.getByText(problems.confirm)).toBeVisible();
  await main.getByRole("checkbox").check();
  await button(leases.terminate.submit).click();
  await expect(main.getByText(leaseStatus.TERMINATED, { exact: true })).toBeVisible();
  await expect(schedule.getByText("Moved abroad")).toHaveCount(10);
  await expectNoSidewaysScroll(page);

  await main.getByRole("link", { name: /L1/ }).click();
  await expect(main.getByText(text.propertyStatus.VACANT)).toBeVisible();
  await main.getByRole("link", { name: properties.lease.history }).click();
  await expect(main.getByText(leases.ofProperty)).toBeVisible();
  await expect(main.getByRole("listitem")).toHaveCount(2);
});

test("finds the leases that need attention, and explains why", async ({ page, language, text }) => {
  const { leases, leaseStatus } = text;
  const main = page.getByRole("main");
  await signIn(page, language, text, DEMO);
  await page.getByRole("link", { name: text.navigation.leases, exact: true }).click();
  await main.getByRole("link", { name: leaseStatus.DRAFT, exact: true }).click();
  await expect(page).toHaveURL(/status=DRAFT/);
  await expect(main.getByText(leaseStatus.ACTIVE, { exact: true })).toHaveCount(1); // the filter
  await main.getByRole("link", { name: /Rami Example/ }).click();
  await expect(main.getByText("$3,000.00")).toBeVisible();
  const different = main.getByRole("listitem").filter({ hasText: "$900.00" });
  await expect(different).toBeVisible();

  await page.getByRole("link", { name: text.navigation.dashboard, exact: true }).click();
  await main
    .getByRole("listitem")
    .filter({ hasText: "Karim Haddad" })
    .getByRole("link", { name: text.dashboard.alerts.openLease })
    .click();
  await expect(main.getByText(leases.warnings.PAST_AGREED_END)).toBeVisible();
  await expect(main.getByText(leases.terminate.open)).toHaveCount(0); // it is past its end
  await main.getByText(leases.end.open).click();
  await main.getByRole("button", { name: leases.end.submit }).click();
  await expect(main.getByText(leases.problems.confirm)).toBeVisible();
  await expect(main.getByText(leaseStatus.ACTIVE, { exact: true })).toBeVisible();
});
