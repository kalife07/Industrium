import { setRequestLocale } from "next-intl/server";
import { useTranslations } from "next-intl";
import { use } from "react";

import { ActionForm } from "@/components/ui/action-form";
import { PageTitle } from "@/components/ui/page-title";
import { linkStyle } from "@/components/ui/styles";
import { Link } from "@/i18n/navigation";
import type { Locale } from "@/i18n/routing";
import { signIn } from "@/lib/auth/actions";

export default function SignInPage({ params }: PageProps<"/[locale]/sign-in">) {
  setRequestLocale(use(params).locale as Locale);
  const t = useTranslations("signIn");
  const form = useTranslations("form");
  return (
    <>
      <PageTitle title={t("title")} />
      <ActionForm
        action={signIn}
        submit={t("submit")}
        fields={[
          { name: "email", label: form("email"), type: "email", autoComplete: "username" },
          {
            name: "password",
            label: form("password"),
            type: "password",
            autoComplete: "current-password",
          },
        ]}
      />
      <Link href="/forgot-password" className={linkStyle}>
        {t("forgot")}
      </Link>
      <p>
        {t("noAccount")}{" "}
        <Link href="/sign-up" className={linkStyle}>
          {t("signUp")}
        </Link>
      </p>
    </>
  );
}
