import { useTranslations } from "next-intl";
import { setRequestLocale } from "next-intl/server";
import { use } from "react";

import { ActionForm } from "@/components/ui/action-form";
import { PageTitle } from "@/components/ui/page-title";
import type { Locale } from "@/i18n/routing";
import { forgotPassword } from "@/lib/auth/actions";

export default function ForgotPasswordPage({ params }: PageProps<"/[locale]/forgot-password">) {
  setRequestLocale(use(params).locale as Locale);
  const t = useTranslations("forgotPassword");
  const form = useTranslations("form");
  return (
    <>
      <PageTitle title={t("title")} intro={t("intro")} />
      <ActionForm
        action={forgotPassword}
        submit={t("submit")}
        fields={[{ name: "email", label: form("email"), type: "email", autoComplete: "username" }]}
      />
    </>
  );
}
