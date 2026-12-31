import { DEMO, expect, expectNoSidewaysScroll, signIn, test } from "./fixtures";

const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
  "base64",
);
const PDF = Buffer.from("%PDF-1.7\n1 0 obj\n<<>>\nendobj\nstartxref\n9\n%%EOF\n");

test.beforeEach(async ({ page, language, text }) => {
  await signIn(page, language, text, DEMO);
  await expect(page.getByRole("heading", { name: text.dashboard.title })).toBeVisible();
});

test("adds a property with a title deed and photos, changes it, then deletes it", async ({
  page,
  language,
  text,
}) => {
  const { fields, problems } = text.properties;
  const reference = `T-${crypto.randomUUID().slice(0, 8)}`;
  const main = page.getByRole("main");
  const field = (name: string) => main.getByLabel(name, { exact: true });

  await page.getByRole("link", { name: text.navigation.properties, exact: true }).click();
  await main.getByRole("link", { name: text.properties.add }).click();
  await field(fields.reference).fill("A1"); // the demo data already has it
  await field(fields.caza).selectOption(text.caza.METN);
  await field(fields.hasStorage).check();
  // Under renovation, so the demo occupancy that another test reads doesn't change.
  await field(fields.status).selectOption(text.propertyStatus.UNDER_RENOVATION);
  await main.getByRole("button", { name: text.properties.save }).click();
  await expect(field(fields.type)).toBeFocused(); // the first of the missing fields
  await expect(field(fields.city)).toHaveAttribute("aria-invalid", "true");
  await expect(field(fields.caza)).toHaveValue("METN"); // nothing to type again
  await expect(field(fields.status)).toHaveValue("UNDER_RENOVATION");
  await expect(field(fields.hasStorage)).toBeChecked();

  await field(fields.type).selectOption(text.propertyType.OFFICE);
  await field(fields.city).fill("Dbayeh");
  await field(fields.areaM2).fill("٨٥٫٥");
  await main.getByRole("button", { name: text.properties.save }).click();
  await expect(main.getByText(problems.referenceUsed)).toBeVisible();
  await field(fields.reference).fill(reference);
  await main.getByRole("button", { name: text.properties.save }).click();

  await expect(main.getByRole("heading", { level: 1 })).toContainText(reference);
  await expect(main.getByText("85.5")).toBeVisible();

  const [deedInput, photoInput] = [
    main.getByLabel(text.documents.addTitleDeed),
    main.getByLabel(text.documents.addPhotos),
  ];
  await deedInput.setInputFiles({ name: "sanad.pdf", mimeType: "application/pdf", buffer: PDF });
  const deed = main.getByRole("link", { name: "sanad.pdf" });
  await expect(deed).toBeVisible();
  const opened = await page.request.get((await deed.getAttribute("href")) ?? "");
  expect([opened.status(), await opened.body()]).toEqual([200, PDF]);

  await photoInput.setInputFiles([
    { name: "fake.png", mimeType: "image/png", buffer: Buffer.from("not a photo") },
    { name: "front.png", mimeType: "image/png", buffer: PNG },
  ]);
  const photo = main.getByRole("img", { name: "front.png" });
  await expect(photo).toBeVisible();
  await expect(photo).toHaveJSProperty("naturalWidth", 1); // it was really loaded
  await expect(main.getByRole("alert")).toContainText("fake.png");

  const mapInput = main.getByLabel(text.documents.addMap);
  await mapInput.setInputFiles({ name: "map.pdf", mimeType: "application/pdf", buffer: PDF });
  await expect(main.getByText(text.documents.problems.mapType)).toBeVisible();
  await mapInput.setInputFiles({ name: "map.png", mimeType: "image/png", buffer: PNG });
  const map = main.getByRole("img", { name: "map.png" });
  await expect(map).toBeVisible();
  await expect(map).toHaveJSProperty("naturalWidth", 1);
  await expect(main.getByText(text.documents.problems.mapType)).toHaveCount(0);
  await expectNoSidewaysScroll(page);

  await main.getByRole("link", { name: text.properties.edit }).click();
  await expect(field(fields.areaM2)).toHaveValue("85.50");
  await expect(field(fields.type)).toHaveValue("OFFICE");
  await field(fields.building).fill("Test Tower");
  await main.getByRole("button", { name: text.properties.save }).click();
  await expect(main.getByRole("paragraph").filter({ hasText: "Test Tower" })).toBeVisible();
  await expect(main.getByRole("link", { name: /Test Tower/ })).toBeVisible();

  // Not while files are linked to it.
  const removal = main.getByRole("group").filter({ hasText: text.properties.delete.text });
  const deleteProperty = async () => {
    await main.getByText(text.properties.delete.open).click();
    await removal.getByRole("button").click();
  };
  await deleteProperty();
  await expect(removal.getByRole("alert")).toHaveText(problems.inUse);
  for (const name of ["sanad.pdf", "map.png", "front.png"]) {
    const item = main.getByRole("listitem").filter({
      has: page.getByLabel(text.documents.deleteNamed.replace("{name}", name)),
    });
    await item.getByLabel(text.documents.deleteNamed.replace("{name}", name)).click();
    await item.getByRole("button").click();
    await expect(item).toHaveCount(0);
  }
  await removal.getByRole("button").click();
  await expect(page).toHaveURL(new RegExp(`/${language}/properties$`));
  await field(text.properties.filters.search).fill(reference);
  await main.getByRole("button", { name: text.properties.filters.apply }).click();
  await expect(main.getByText(text.properties.noResults)).toBeVisible();
});

test("shows a building as one entry, opens its units, and starts a new one there", async ({
  page,
  text,
}) => {
  const main = page.getByRole("main");
  const { building } = text.properties;
  const units = main.getByRole("listitem");
  await page.getByRole("link", { name: text.navigation.properties, exact: true }).click();
  const marina = main.getByRole("link", { name: /Marina Tower/ });
  await expect(marina).toHaveCount(1);
  await expect(main.getByText("Cafe Zeytoun")).toHaveCount(0); // its tenants are one step further
  await expectNoSidewaysScroll(page);

  await marina.click();
  await expect(page.getByRole("heading", { level: 1, name: "Marina Tower" })).toBeVisible();
  await expect(units).toHaveCount(4);
  for (const [index, reference] of ["M1", "M2", "M3", "M4"].entries()) {
    await expect(units.nth(index)).toContainText(reference);
  }
  await expect(units.first()).toContainText("Cafe Zeytoun");
  await expectNoSidewaysScroll(page);

  await units.nth(2).getByRole("link").click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("M3");
  await expect(main.getByText("Samir Example")).toBeVisible();
  await expect(main.getByRole("link", { name: text.properties.edit })).toBeVisible();
  await main.getByRole("link", { name: /Marina Tower/ }).click();
  await expect(units).toHaveCount(4);

  await main.getByRole("link", { name: building.addUnit }).click();
  const field = (name: string) => main.getByLabel(name, { exact: true });
  await expect(field(text.properties.fields.building)).toHaveValue("Marina Tower");
  await expect(field(text.properties.fields.city)).toHaveValue("Jounieh");
  await expect(field(text.properties.fields.caza)).toHaveValue("KESERWAN");
});

test("filters the list and keeps the filters inside a building and in another language", async ({
  page,
  text,
}) => {
  const main = page.getByRole("main");
  await page.getByRole("link", { name: text.navigation.properties, exact: true }).click();
  await main.getByLabel(text.properties.filters.search).fill("cedar");
  await main.getByLabel(text.properties.filters.status).selectOption(text.propertyStatus.RENTED);
  await main.getByRole("button", { name: text.properties.filters.apply }).click();
  await expect(page).toHaveURL(/q=cedar/);
  await expect(main.getByRole("listitem")).toHaveCount(1);

  await main.getByRole("link", { name: /Cedar/ }).click();
  await expect(main.getByRole("listitem")).toHaveCount(2);
  await expect(main.getByText("Karim Haddad")).toBeVisible();
  await expect(main.getByText("Maya Khoury")).toBeVisible();

  await page.getByRole("link", { name: "Français" }).click();
  await expect(page).toHaveURL(/\/fr\/properties\/building\?.*q=cedar/);
  await expect(main.getByRole("listitem")).toHaveCount(2);
  await main.getByRole("link", { name: "Afficher tous les lots" }).click();
  await expect(main.getByRole("listitem")).toHaveCount(3);

  await main.getByRole("link", { name: /A1/ }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("A1");
  await page.goto(page.url().replace(/[0-9a-f-]{36}$/, crypto.randomUUID()));
  await expect(page.getByRole("heading", { name: "Page introuvable" })).toBeVisible();
});
