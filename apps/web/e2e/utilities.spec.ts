import { DEMO, expect, expectNoSidewaysScroll, signIn, test } from "./fixtures";

test.beforeEach(async ({ page, language, text }) => {
  await signIn(page, language, text, DEMO);
  await expect(page.getByRole("heading", { name: text.dashboard.title })).toBeVisible();
});

test("a new property gets its own box, with water, electricity, tax and maintenance", async ({
  page,
  language,
  text,
}) => {
  const { fields, sections } = text.utilities;
  const reference = `U-${crypto.randomUUID().slice(0, 8)}`;
  const main = page.getByRole("main");
  const menu = (name: string) => page.getByRole("link", { name, exact: true }).click();

  await menu(text.navigation.properties);
  await main.getByRole("link", { name: text.properties.add }).click();
  // The list has fields with the same names.
  await expect(main.getByRole("heading", { name: text.properties.add })).toBeVisible();
  const field = (name: string) => main.getByLabel(name, { exact: true });
  await field(text.properties.fields.type).selectOption("OFFICE");
  await field(text.properties.fields.caza).selectOption("METN");
  await field(text.properties.fields.city).fill("Dbayeh");
  await field(text.properties.fields.reference).fill(reference);
  // Under renovation, so the demo occupancy that another test reads doesn't change.
  await field(text.properties.fields.status).selectOption("UNDER_RENOVATION");
  await main.getByRole("button", { name: text.properties.save }).click();
  await expect(main.getByRole("heading", { level: 1 })).toContainText(reference);
  const property = page.url();

  await menu(text.navigation.utilities);
  await field(text.utilities.search).fill(reference);
  await main.getByRole("button", { name: text.utilities.apply }).click();
  const box = main.getByRole("listitem").filter({ hasText: reference });
  await expect(box).toContainText(text.utilities.noAmounts);
  await box.getByRole("link").click();
  await expect(main.getByRole("heading", { level: 1 })).toContainText(reference);

  const section = (title: string) =>
    main
      .locator("section")
      .filter({ has: page.getByRole("heading", { name: title, exact: true }) });
  const utilities = section(sections.utilities);
  const save = (part: typeof utilities) =>
    part.getByRole("button", { name: text.utilities.save }).click();
  const [waterAmount, electricityAmount] = [
    utilities.locator("[name=waterAmount]"),
    utilities.locator("[name=electricityAmount]"),
  ];
  await expect(waterAmount).toBeHidden(); // until the box is ticked
  await utilities.getByLabel(fields.water).check();
  await expect(waterAmount).toBeVisible();
  await expect(electricityAmount).toBeHidden();
  await save(utilities);
  await expect(utilities.getByText(text.form.required)).toBeVisible();
  await waterAmount.fill("٤٥٫٥");
  await save(utilities);
  await expect(utilities.getByText(text.utilities.saved)).toBeVisible();
  await expect(waterAmount).toHaveValue("45.50");

  const tax = section(sections.tax);
  await tax.getByLabel(fields.amount).fill("1000.5");
  await tax.getByLabel(fields.currency).selectOption("LBP");
  await save(tax);
  await expect(tax.getByText(text.utilities.problems.lbpDecimals)).toBeVisible();
  await tax.getByLabel(fields.amount).fill("2,500,000");
  await save(tax);
  await expect(tax.getByText(text.utilities.saved)).toBeVisible();
  const maintenance = section(sections.maintenance);
  await maintenance.getByLabel(fields.amount).fill("30");
  await save(maintenance);
  await expect(maintenance.getByText(text.utilities.saved)).toBeVisible();
  await expectNoSidewaysScroll(page);

  await page.reload();
  await expect(utilities.getByLabel(fields.water)).toBeChecked();
  await expect(utilities.getByLabel(fields.electricity)).not.toBeChecked();
  await expect(tax.getByLabel(fields.amount)).toHaveValue("2500000");
  await expect(tax.getByLabel(fields.currency)).toHaveValue("LBP");
  await expect(maintenance.getByLabel(fields.amount)).toHaveValue("30");
  await utilities.getByLabel(fields.water).uncheck();
  await save(utilities);
  await expect(utilities.getByText(text.utilities.saved)).toBeVisible();
  await page.reload();
  await expect(utilities.getByLabel(fields.water)).not.toBeChecked();

  // The box goes with its property.
  await main.getByRole("link", { name: text.utilities.openProperty }).click();
  await expect(page).toHaveURL(property);
  await main.getByText(text.properties.delete.open).click();
  await main.getByRole("button", { name: text.properties.delete.confirm }).click();
  await expect(page).toHaveURL(new RegExp(`/${language}/properties$`));
  await page.goto(`/${language}/utilities?q=${reference}`);
  await expect(main.getByText(text.utilities.noResults)).toBeVisible();
});

test("adds a place by hand, renames it, then deletes it", async ({ page, language, text }) => {
  const main = page.getByRole("main");
  const name = `Village house ${crypto.randomUUID().slice(0, 8)}`;
  await page.getByRole("link", { name: text.navigation.utilities, exact: true }).click();
  await main.getByRole("link", { name: text.utilities.add }).click();
  await main.getByRole("button", { name: text.utilities.create }).click();
  await expect(main.getByText(text.form.required)).toBeVisible();
  await main.getByLabel(text.utilities.fields.name).fill(name);
  await main.getByRole("button", { name: text.utilities.create }).click();
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
  await expect(main.getByText(text.utilities.byHand)).toBeVisible();

  await main.getByText(text.utilities.rename.open).click();
  await main.getByLabel(text.utilities.fields.name).fill(`${name} 2`);
  await main.getByRole("button", { name: text.utilities.rename.submit }).click();
  await expect(page.getByRole("heading", { level: 1, name: `${name} 2` })).toBeVisible();

  await page.goto(`/${language}/properties?q=${encodeURIComponent(name)}`);
  await expect(main.getByText(text.properties.noResults)).toBeVisible();
  await page.goto(`/${language}/utilities?q=${encodeURIComponent(name)}`);
  await main.getByRole("link", { name: `${name} 2` }).click();
  await main.getByText(text.utilities.delete.open).click();
  await main.getByRole("button", { name: text.utilities.delete.confirm }).click();
  await expect(page).toHaveURL(new RegExp(`/${language}/utilities$`));
});
