import { DEMO, expect, expectNoSidewaysScroll, signIn, test } from "./fixtures";

test.beforeEach(async ({ page, language, text }) => {
  await signIn(page, language, text, DEMO);
  await expect(page.getByRole("heading", { name: text.dashboard.title })).toBeVisible();
});

test("shows the demo figures", async ({ page, language, text }) => {
  await expect(page.locator("html")).toHaveAttribute("dir", language === "ar" ? "rtl" : "ltr");
  await expect(page.getByText("Cedar Rentals")).toBeVisible();

  const tile = (name: string) =>
    page.locator("section").filter({ has: page.getByRole("heading", { name, exact: true }) });
  const owed = tile(text.dashboard.outstanding);
  await expect(owed).toContainText("$1,300.00");
  await expect(owed).toContainText("45,000,000");
  await expect(tile(text.dashboard.occupancy)).toContainText(/80\p{Cf}*%/u);

  await expect(page.getByText("Maya Khoury").first()).toBeVisible();
  await expect(page.getByText("Karim Haddad")).toBeVisible();
  await expect(page.getByRole("main").getByRole("alert")).toHaveCount(0);
  await expectNoSidewaysScroll(page);
});

test("changes the period and the chart's currency, and keeps them in another language", async ({
  page,
  text,
}) => {
  await page.getByRole("link", { name: text.dashboard.period["last-month"] }).click();
  await expect(page).toHaveURL(/period=last-month/);
  await page.getByRole("link", { name: "LBP", exact: true }).click();
  await expect(page).toHaveURL(/currency=LBP/);
  await expect(page.getByRole("link", { name: "LBP", exact: true })).toHaveAttribute(
    "aria-current",
    "true",
  );
  await page.getByText(text.dashboard.chart.table).click();
  await expect(page.getByRole("table")).toContainText("45,000,000");
  await expectNoSidewaysScroll(page);

  await page.getByRole("link", { name: "Français" }).click();
  await expect(page).toHaveURL(/\/fr\/dashboard\?.*period=last-month/);
  await expect(page.getByRole("heading", { name: "Tableau de bord" })).toBeVisible();
});
