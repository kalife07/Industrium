import "server-only";

import { getLocale, getTranslations } from "next-intl/server";

import type { ApiError } from "./api";
import type { FormState } from "./form";
import { formatRate } from "./format";

/** For `RATE_CONFIRMATION_REQUIRED`: one zero more or less is an easy slip. */
export async function askAboutRate(error: ApiError): Promise<FormState> {
  const t = await getTranslations("settings.rate");
  const rate = `\u2068${formatRate(error.detail("currentRate"), await getLocale())}\u2069`;
  return { confirm: t("confirm"), fields: { confirm: t("unusual", { rate }) } };
}
