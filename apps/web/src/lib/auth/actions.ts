"use server";

import type { AuthError } from "@supabase/supabase-js";
import { getLocale, getTranslations } from "next-intl/server";

import { redirect } from "@/i18n/navigation";

import { ApiError, apiPost } from "../api";
import { toE164 } from "../phone";
import { getSupabase } from "../supabase";
import { type FormState, isEmail, MIN_PASSWORD_LENGTH } from "./form";

function read(form: FormData, name: string): string {
  const value = form.get(name);
  return typeof value === "string" ? value : "";
}

async function goTo(href: string): Promise<never> {
  return redirect({ href, locale: await getLocale() });
}

async function explain(error: AuthError): Promise<string> {
  const t = await getTranslations("form");
  if (error.code === "invalid_credentials") return t("wrongCredentials");
  if (error.code === "over_request_rate_limit" || error.code === "over_email_send_rate_limit") {
    return t("tooManyAttempts");
  }
  if (error.code === "weak_password") return t("weakPassword");
  console.error("Supabase Auth:", error.code ?? error.name);
  return t("tryLater");
}

async function checkEmail(form: FormData) {
  const t = await getTranslations("form");
  const email = read(form, "email").trim();
  const fields: Record<string, string> = isEmail(email) ? {} : { email: t("emailInvalid") };
  return { t, email, fields };
}

export async function signIn(_: FormState, form: FormData): Promise<FormState> {
  const { t, email, fields } = await checkEmail(form);
  const password = read(form, "password");
  if (!password) fields.password = t("required");
  if (Object.keys(fields).length) return { fields, values: { email } };

  const supabase = await getSupabase();
  const { error } = await supabase.auth.signInWithPassword({ email, password });
  if (error?.code === "email_not_confirmed") return goTo("/check-email");
  if (error) return { message: await explain(error), values: { email } };
  return goTo("/dashboard");
}

export async function signUp(_: FormState, form: FormData): Promise<FormState> {
  const { t, email, fields } = await checkEmail(form);
  const password = read(form, "password");
  if (password.length < MIN_PASSWORD_LENGTH) {
    fields.password = t("passwordShort", { length: MIN_PASSWORD_LENGTH });
  }
  if (Object.keys(fields).length) return { fields, values: { email } };

  const supabase = await getSupabase();
  const { error } = await supabase.auth.signUp({
    email,
    password,
    options: { data: { locale: await getLocale() } }, // the language of the emails
  });
  // The same page whether or not the address already has an account, so nobody can find out.
  if (error && error.code !== "user_already_exists") {
    return { message: await explain(error), values: { email } };
  }
  return goTo("/check-email");
}

export async function resendConfirmation(_: FormState, form: FormData): Promise<FormState> {
  const { t, email, fields } = await checkEmail(form);
  if (fields.email) return { fields, values: { email } };
  const supabase = await getSupabase();
  const { error } = await supabase.auth.resend({ type: "signup", email });
  if (error) return { message: await explain(error), values: { email } };
  return { done: t("emailSent") };
}

/** Opening the link only shows a button, because mail scanners open links by themselves. */
export async function confirmEmail(tokenHash: string): Promise<FormState> {
  const supabase = await getSupabase();
  const { error } = await supabase.auth.verifyOtp({ type: "email", token_hash: tokenHash });
  if (error) return { message: (await getTranslations("form"))("linkInvalid") };
  return goTo("/dashboard");
}

export async function forgotPassword(_: FormState, form: FormData): Promise<FormState> {
  const { t, email, fields } = await checkEmail(form);
  if (fields.email) return { fields, values: { email } };
  const supabase = await getSupabase();
  const { error } = await supabase.auth.resetPasswordForEmail(email);
  if (error) return { message: await explain(error), values: { email } };
  return { done: t("emailSent") };
}

export async function resetPassword(
  tokenHash: string,
  _: FormState,
  form: FormData,
): Promise<FormState> {
  const t = await getTranslations("form");
  const password = read(form, "password");
  // Checked first, because the link works only once.
  if (password.length < MIN_PASSWORD_LENGTH) {
    return { fields: { password: t("passwordShort", { length: MIN_PASSWORD_LENGTH }) } };
  }
  const supabase = await getSupabase();
  const link = await supabase.auth.verifyOtp({ type: "recovery", token_hash: tokenHash });
  if (link.error) return { message: t("linkInvalid") };

  const { error } = await supabase.auth.updateUser({ password });
  if (error && error.code !== "same_password") {
    await supabase.auth.signOut({ scope: "local" });
    return { message: `${await explain(error)} ${t("linkUsed")}` };
  }
  await supabase.auth.signOut({ scope: "others" }); // whoever knew the old password
  return goTo("/dashboard");
}

export async function signOut(): Promise<void> {
  const supabase = await getSupabase();
  await supabase.auth.signOut({ scope: "local" });
  await goTo("/sign-in");
}

export async function createOrganization(_: FormState, form: FormData): Promise<FormState> {
  const t = await getTranslations("form");
  const values = {
    name: read(form, "name").trim(),
    fullName: read(form, "fullName").trim(),
    phone: read(form, "phone").trim(),
  };
  const phone = values.phone ? toE164(values.phone) : null;
  const fields: Record<string, string> = {};
  if (!values.name) fields.name = t("required");
  if (!values.fullName) fields.fullName = t("required");
  if (values.phone && !phone) fields.phone = t("phoneInvalid");
  if (Object.keys(fields).length) return { fields, values };

  try {
    await apiPost("/api/v1/organizations", {
      name: values.name,
      fullName: values.fullName,
      phone,
      locale: await getLocale(),
    });
  } catch (error) {
    if (!(error instanceof ApiError)) throw error;
    if (error.code === "VALIDATION_ERROR") {
      return {
        fields: Object.fromEntries(error.fields.map(({ field }) => [field, t("invalid")])),
        values,
      };
    }
    // Already created, for example by a double click: the dashboard is the right place.
    if (error.code !== "ACCOUNT_ALREADY_EXISTS") return { message: t("tryLater"), values };
  }
  return goTo("/dashboard");
}
