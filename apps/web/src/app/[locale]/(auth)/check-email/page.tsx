import { useTranslations } from "next-intl";
import { setRequestLocale } from "next-intl/server";
import { use } from "react";

import { ActionForm } from "@/components/ui/action-form";
import { PageTitle } from "@/components/ui/page-title";
import { linkStyle } from "@/components/ui/styles";
import { Link } from "@/i18n/navigation";
import type { Locale } from "@/i18n/routing";
import { resendConfirmation } from "@/lib/auth/actions";

export default function CheckEmailPage({ params }: PageProps<"/[locale]/check-email">) {
  setRequestLocale(use(params).locale as Locale);
  const t = useTranslations("checkEmail");
  const form = useTranslations("form");
  return (
    <>
      <PageTitle title={t("title")} intro={t("intro")} />
      <p>
        {t("haveAccount")}{" "}
        <Link href="/sign-in" className={linkStyle}>
          {t("signIn")}
        </Link>
      </p>
      <h2 className="font-semibold">{t("notReceived")}</h2>
      <ActionForm
        action={resendConfirmation}
        submit={t("resend")}
        fields={[{ name: "email", label: form("email"), type: "email", autoComplete: "username" }]}
      />
    </>
  );
}
