import { DEMO, expect, expectNoSidewaysScroll, signIn, test } from "./fixtures";

const PDF = Buffer.from("%PDF-1.7\n1 0 obj\n<<>>\nendobj\nstartxref\n9\n%%EOF\n");

test.beforeEach(async ({ page, language, text }) => {
  await signIn(page, language, text, DEMO);
  await expect(page.getByRole("heading", { name: text.dashboard.title })).toBeVisible();
  await page.getByRole("link", { name: text.navigation.tenants, exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: text.tenants.title })).toBeVisible();
});

test("adds a tenant with a copy of their passport, archives, restores and deletes them", async ({
  page,
  language,
  text,
}) => {
  const { fields } = text.tenants;
  const name = `Test ${crypto.randomUUID().slice(0, 8)}`;
  const main = page.getByRole("main");
  const field = (label: string) => main.getByLabel(label, { exact: true });
  const heading = main.getByRole("heading", { level: 1 });
  const save = main.getByRole("button", { name: text.tenants.save });

  await main.getByRole("link", { name: text.tenants.add }).click();
  await field(fields.phone).fill("12");
  await field(fields.nationality).selectOption("FR");
  await field(fields.idDocumentNumber).fill("٠٠١٢٣٤٥");
  await save.click();
  await expect(field(fields.fullName)).toBeFocused(); // the first of the wrong fields
  await expect(main.getByText(text.form.phoneInvalid)).toBeVisible();
  await expect(field(fields.idDocumentType)).toHaveAttribute("aria-invalid", "true");
  await expect(field(fields.nationality)).toHaveValue("FR"); // nothing to type again

  await field(fields.fullName).fill(name);
  await field(fields.phone).fill("٠٣/٩٩٩ ٩٩٩");
  await field(fields.idDocumentType).selectOption("PASSPORT");
  await save.click();
  await expect(heading).toHaveText(name);
  await expect(main.getByRole("link", { name: "+9613999999" })).toBeVisible();
  await expect(main.getByText("0012345", { exact: true })).toBeVisible();

  await main
    .getByLabel(text.documents.addPassport)
    .setInputFiles({ name: "passport.pdf", mimeType: "application/pdf", buffer: PDF });
  const copy = main.getByRole("link", { name: "passport.pdf" });
  await expect(copy).toBeVisible();
  const opened = await page.request.get((await copy.getAttribute("href")) ?? "");
  expect([opened.status(), await opened.body()]).toEqual([200, PDF]);
  await expectNoSidewaysScroll(page);

  await main.getByRole("link", { name: text.tenants.edit }).click();
  await expect(field(fields.idDocumentNumber)).toHaveValue("0012345");
  await field(fields.fullName).fill(`${name} Ltd`);
  await save.click();
  await expect(heading).toHaveText(`${name} Ltd`);

  const search = async (archived: boolean) => {
    await page.goto(`/${language}/tenants${archived ? "?archived=true" : ""}`);
    await field(text.tenants.search).fill(name);
    await main.getByRole("button", { name: text.tenants.apply }).click();
    await expect(page).toHaveURL(/q=Test/);
  };
  await main.getByText(text.tenants.archive.open).click();
  await main.getByRole("button", { name: text.tenants.archive.confirm, exact: true }).click();
  await expect(main.getByText(text.tenants.isArchived)).toBeVisible();
  await search(false);
  await expect(main.getByText(text.tenants.noResults)).toBeVisible();
  await search(true);
  await main.getByRole("link", { name }).click();
  await main.getByRole("button", { name: text.tenants.restore }).click();
  await expect(main.getByText(text.tenants.isArchived)).toHaveCount(0);

  await main.getByText(text.tenants.delete.open).click();
  await main.getByRole("button", { name: text.tenants.delete.confirm }).click();
  await expect(page).toHaveURL(new RegExp(`/${language}/tenants$`));
  await search(false);
  await expect(main.getByText(text.tenants.noResults)).toBeVisible();
});

test("shows what a tenant rents and owes, and keeps one with a lease", async ({ page, text }) => {
  const main = page.getByRole("main");
  await main.getByLabel(text.tenants.search).fill("٧٠/٠٠٠ ٠٠٢");
  await main.getByRole("button", { name: text.tenants.apply }).click();
  await expect(page).toHaveURL(/q=/);
  await expect(main.getByRole("listitem")).toHaveCount(1);
  await expectNoSidewaysScroll(page);

  await main.getByRole("link", { name: /Maya Khoury/ }).click();
  await expect(main.getByText("$1,300.00").first()).toBeVisible();
  await expect(main.getByText(text.tenants.delete.open)).toHaveCount(0); // it could never work
  await main.getByText(text.tenants.archive.open).click();
  await main.getByRole("button", { name: text.tenants.archive.confirm, exact: true }).click();
  await expect(main.getByRole("alert")).toHaveText(text.tenants.problems.activeLease);

  await main.getByRole("link", { name: /A2/ }).click();
  await expect(main.getByRole("heading", { level: 1 })).toContainText("A2");
  await main.getByRole("link", { name: "Maya Khoury" }).click();
  await expect(main.getByRole("heading", { level: 1 })).toHaveText("Maya Khoury");
});
