import { getTranslations } from "next-intl/server";

import { ActionForm } from "@/components/ui/action-form";
import { PageTitle } from "@/components/ui/page-title";
import { linkStyle } from "@/components/ui/styles";
import { Link } from "@/i18n/navigation";
import { resetPassword } from "@/lib/auth/actions";
import { MIN_PASSWORD_LENGTH } from "@/lib/auth/form";

export default async function ResetPasswordPage({
  searchParams,
}: PageProps<"/[locale]/reset-password">) {
  const { token_hash: token } = await searchParams;
  const t = await getTranslations("resetPassword");
  const form = await getTranslations("form");
  return (
    <>
      <PageTitle title={t("title")} />
      <ActionForm
        action={resetPassword.bind(null, String(token ?? ""))}
        submit={t("submit")}
        fields={[
          {
            name: "password",
            label: form("newPassword"),
            type: "password",
            autoComplete: "new-password",
            hint: form("passwordHint", { length: MIN_PASSWORD_LENGTH }),
          },
        ]}
      />
      <Link href="/forgot-password" className={linkStyle}>
        {t("newLink")}
      </Link>
    </>
  );
}
