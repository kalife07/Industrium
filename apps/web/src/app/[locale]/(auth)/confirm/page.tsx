import { getTranslations } from "next-intl/server";

import { ActionForm } from "@/components/ui/action-form";
import { PageTitle } from "@/components/ui/page-title";
import { confirmEmail } from "@/lib/auth/actions";

export default async function ConfirmPage({ searchParams }: PageProps<"/[locale]/confirm">) {
  const { token_hash: token } = await searchParams;
  const t = await getTranslations("confirm");
  return (
    <>
      <PageTitle title={t("title")} intro={t("intro")} />
      <ActionForm action={confirmEmail.bind(null, String(token ?? ""))} submit={t("submit")} />
    </>
  );
}
