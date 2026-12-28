import { expect, test as base, type Page } from "@playwright/test";

import ar from "../messages/ar.json" with { type: "json" };
import en from "../messages/en.json" with { type: "json" };

export type Options = { language: "ar" | "en" };

const MAILPIT = "http://127.0.0.1:54324/api/v1";
export const DEMO = { email: "demo@example.com", password: "demo-only-password" };

export const test = base.extend<Options & { text: typeof en }>({
  language: ["en", { option: true }],
  text: async ({ language }, provide) => provide(language === "ar" ? ar : en),
});
export { expect };

/** Of the messages Supabase sends. */
export const SUBJECTS = {
  ar: {
    confirm: "تأكيد بريدك الإلكتروني في Industrium",
    reset: "اختيار كلمة مرور جديدة في Industrium",
  },
  en: {
    confirm: "Confirm your email for Industrium",
    reset: "Choose a new password for Industrium",
  },
};

export function newEmail(): string {
  return `e2e-${crypto.randomUUID()}@example.com`;
}

type Mail = { ID: string; Subject: string };

/** Waits for a message to this address and returns its subject and link. */
export async function readMail(address: string, subject: string): Promise<string> {
  let link = "";
  await expect
    .poll(async () => {
      const query = encodeURIComponent(`to:"${address}"`);
      const found = await fetch(`${MAILPIT}/search?query=${query}`);
      const { messages } = (await found.json()) as { messages: Mail[] };
      const mail = messages.find((message) => message.Subject === subject);
      if (!mail) return "";
      const body = await fetch(`${MAILPIT}/message/${mail.ID}`);
      const { HTML } = (await body.json()) as { HTML: string };
      link = /href="([^"]+)"/.exec(HTML)?.[1]?.replaceAll("&amp;", "&") ?? "";
      return link;
    })
    .not.toBe("");
  return link;
}

export async function signIn(
  page: Page,
  language: string,
  text: typeof en,
  account: { email: string; password: string },
) {
  await page.goto(`/${language}/sign-in`);
  await page.getByLabel(text.form.email).fill(account.email);
  await page.getByLabel(text.form.password).fill(account.password);
  await page.getByRole("button", { name: text.signIn.submit }).click();
}

/** Signs up a new agency, for a test whose records can't be deleted from the demo data again. */
export async function newAgency(page: Page, language: "ar" | "en", text: typeof en) {
  const email = newEmail();
  await page.goto(`/${language}/sign-up`);
  await page.getByLabel(text.form.email).fill(email);
  await page.getByLabel(text.form.password).fill("a-long-test-password");
  await page.getByRole("button", { name: text.signUp.submit }).click();
  await expect(page.getByRole("heading", { name: text.checkEmail.title })).toBeVisible();
  await page.goto(await readMail(email, SUBJECTS[language].confirm));
  await page.getByRole("button", { name: text.confirm.submit }).click();
  await page.getByLabel(text.onboarding.name).fill("Test Agency");
  await page.getByLabel(text.onboarding.fullName).fill("Test Person");
  await page.getByRole("button", { name: text.onboarding.submit }).click();
  await expect(page.getByRole("heading", { name: text.dashboard.title })).toBeVisible();
}

export async function expectNoSidewaysScroll(page: Page) {
  const extra = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(extra).toBe(0);
}
