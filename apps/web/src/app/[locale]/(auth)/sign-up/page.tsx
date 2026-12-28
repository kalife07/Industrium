import { useTranslations } from "next-intl";
import { setRequestLocale } from "next-intl/server";
import { use } from "react";

import { ActionForm } from "@/components/ui/action-form";
import { PageTitle } from "@/components/ui/page-title";
import { linkStyle } from "@/components/ui/styles";
import { Link } from "@/i18n/navigation";
import type { Locale } from "@/i18n/routing";
import { signUp } from "@/lib/auth/actions";
import { MIN_PASSWORD_LENGTH } from "@/lib/auth/form";

export default function SignUpPage({ params }: PageProps<"/[locale]/sign-up">) {
  setRequestLocale(use(params).locale as Locale);
  const t = useTranslations("signUp");
  const form = useTranslations("form");
  return (
    <>
      <PageTitle title={t("title")} intro={t("intro")} />
      <ActionForm
        action={signUp}
        submit={t("submit")}
        fields={[
          { name: "email", label: form("email"), type: "email", autoComplete: "username" },
          {
            name: "password",
            label: form("password"),
            type: "password",
            autoComplete: "new-password",
            hint: form("passwordHint", { length: MIN_PASSWORD_LENGTH }),
          },
        ]}
      />
      <p>
        {t("haveAccount")}{" "}
        <Link href="/sign-in" className={linkStyle}>
          {t("signIn")}
        </Link>
      </p>
    </>
  );
}
