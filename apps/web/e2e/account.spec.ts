import { DEMO, expect, expectNoSidewaysScroll, newEmail, readMail, signIn, test } from "./fixtures";

const PASSWORD = "a-long-test-password";
const SUBJECTS = {
  ar: {
    confirm: "تأكيد بريدك الإلكتروني في Industrium",
    reset: "اختيار كلمة مرور جديدة في Industrium",
  },
  en: {
    confirm: "Confirm your email for Industrium",
    reset: "Choose a new password for Industrium",
  },
};

test("signs up, confirms the email, creates the organization, then resets the password", async ({
  page,
  context,
  language,
  text,
}) => {
  const email = newEmail();
  await page.goto(`/${language}/sign-up`);
  await page.getByLabel(text.form.email).fill(email);
  await page.getByLabel(text.form.password).fill("short");
  await page.getByRole("button", { name: text.signUp.submit }).click();
  await expect(page.getByLabel(text.form.password)).toHaveAttribute("aria-invalid", "true");
  await expect(page.getByLabel(text.form.email)).toHaveValue(email); // nothing to type again

  await page.getByLabel(text.form.password).fill(PASSWORD);
  await page.getByRole("button", { name: text.signUp.submit }).click();
  await expect(page.getByRole("heading", { name: text.checkEmail.title })).toBeVisible();

  // Signing in before confirming leads back to the same page.
  await signIn(page, language, text, { email, password: PASSWORD });
  await expect(page.getByRole("heading", { name: text.checkEmail.title })).toBeVisible();

  const link = await readMail(email, SUBJECTS[language].confirm);
  expect(new URL(link).pathname).toBe(`/${language}/confirm`);
  await page.goto(link);
  await page.getByRole("button", { name: text.confirm.submit }).click();

  await expect(page.getByRole("heading", { name: text.onboarding.title })).toBeVisible();
  await page.goto(`/${language}/dashboard`); // not before the organization exists
  await expect(page.getByRole("heading", { name: text.onboarding.title })).toBeVisible();
  await page.getByLabel(text.onboarding.name).fill("Test Agency");
  await page.getByLabel(text.onboarding.fullName).fill("Test Person");
  await page.getByLabel(text.onboarding.phone).fill("12");
  await page.getByRole("button", { name: text.onboarding.submit }).click();
  await expect(page.getByText(text.form.phoneInvalid)).toBeVisible();
  await expectNoSidewaysScroll(page);
  await page.getByLabel(text.onboarding.phone).fill("70 123 456");
  await page.getByRole("button", { name: text.onboarding.submit }).click();

  await expect(page.getByRole("heading", { name: text.dashboard.title })).toBeVisible();
  await expect(page.getByText("Test Agency")).toBeVisible();
  await expect(page.getByText(text.dashboard.empty)).toBeVisible();
  await expect(page.getByText(text.dashboard.noRate)).toBeVisible();

  // The session is out of reach of scripts in the page.
  expect(await page.evaluate(() => document.cookie)).not.toContain("session");
  const session = (await context.cookies()).filter(({ name }) => name.startsWith("session"));
  expect(session.length).toBeGreaterThan(0);
  expect(session.every(({ httpOnly, sameSite }) => httpOnly && sameSite === "Lax")).toBe(true);

  await page.getByRole("button", { name: text.navigation.signOut }).click();
  await expect(page.getByRole("heading", { name: text.signIn.title })).toBeVisible();

  await page.getByRole("link", { name: text.signIn.forgot }).click();
  await expect(page.getByRole("heading", { name: text.forgotPassword.title })).toBeVisible();
  await page.getByLabel(text.form.email).fill(email);
  await page.getByRole("button", { name: text.forgotPassword.submit }).click();
  await expect(page.getByText(text.form.emailSent)).toBeVisible();
  const reset = await readMail(email, SUBJECTS[language].reset);
  await page.goto(reset);
  await page.getByLabel(text.form.newPassword).fill("another-test-password");
  await page.getByRole("button", { name: text.resetPassword.submit }).click();
  await expect(page.getByRole("heading", { name: text.dashboard.title })).toBeVisible();

  await page.getByRole("button", { name: text.navigation.signOut }).click();
  await expect(page.getByRole("heading", { name: text.signIn.title })).toBeVisible();
  await page.goto(reset); // a link works once
  await page.getByLabel(text.form.newPassword).fill("yet-another-password");
  await page.getByRole("button", { name: text.resetPassword.submit }).click();
  await expect(page.getByText(text.form.linkInvalid)).toBeVisible();

  await signIn(page, language, text, { email, password: PASSWORD });
  await expect(page.getByText(text.form.wrongCredentials)).toBeVisible();
});

test("an address that already has an account looks the same as a new one", async ({
  page,
  language,
  text,
}) => {
  await page.goto(`/${language}/sign-up`);
  await page.getByLabel(text.form.email).fill(DEMO.email);
  await page.getByLabel(text.form.password).fill(PASSWORD);
  await page.getByRole("button", { name: text.signUp.submit }).click();
  await expect(page.getByRole("heading", { name: text.checkEmail.title })).toBeVisible();
});

test("a visitor who isn't signed in is sent to the sign-in page", async ({
  page,
  language,
  text,
}) => {
  for (const path of ["dashboard", "onboarding", "account-status"]) {
    await page.goto(`/${language}/${path}`);
    await expect(page).toHaveURL(`/${language}/sign-in`);
  }
  await expect(page.getByRole("heading", { name: text.signIn.title })).toBeVisible();
});

test("a made-up confirmation link is refused", async ({ page, language, text }) => {
  await page.goto(`/${language}/confirm?token_hash=made-up`);
  await page.getByRole("button", { name: text.confirm.submit }).click();
  await expect(page.getByText(text.form.linkInvalid)).toBeVisible();
});

test("an expired session renews itself", async ({ page, context, language, text }) => {
  await signIn(page, language, text, DEMO);
  await expect(page.getByRole("heading", { name: text.dashboard.title })).toBeVisible();

  const chunks = (await context.cookies())
    .filter(({ name }) => name.startsWith("session"))
    .sort((a, b) => a.name.localeCompare(b.name));
  const [first] = chunks;
  if (!first) throw new Error("No session cookie");
  const PREFIX = "base64-";
  const encoded = chunks.map(({ value }) => value).join("");
  const session = JSON.parse(Buffer.from(encoded.slice(PREFIX.length), "base64url").toString()) as {
    access_token: string;
    expires_at: number;
  };
  const old = { ...session, access_token: "expired", expires_at: 1 };
  await context.clearCookies({ name: /^session/ });
  await context.addCookies([
    {
      ...first,
      name: "session",
      value: PREFIX + Buffer.from(JSON.stringify(old)).toString("base64url"),
    },
  ]);

  await page.goto(`/${language}/dashboard`);
  await expect(page.getByText("Cedar Rentals")).toBeVisible();
  await page.reload(); // the renewed session was really stored
  await expect(page.getByText("Cedar Rentals")).toBeVisible();
});
