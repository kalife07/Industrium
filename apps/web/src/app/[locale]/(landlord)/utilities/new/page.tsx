import { getTranslations } from "next-intl/server";

import { ActionForm } from "@/components/ui/action-form";
import { PageTitle } from "@/components/ui/page-title";
import { linkStyle } from "@/components/ui/styles";
import { Link } from "@/i18n/navigation";
import { requireAccount } from "@/lib/auth/account";
import { addUtility } from "@/lib/utilities/actions";

export default async function NewUtilityPage() {
  await requireAccount("landlord");
  const t = await getTranslations("utilities");
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-5">
      <PageTitle title={t("add")} intro={t("addIntro")} />
      <ActionForm
        action={addUtility}
        fields={[{ name: "name", label: t("fields.name"), hint: t("hints.name") }]}
        submit={t("create")}
      />
      <Link href="/utilities" className={`${linkStyle} self-start`}>
        {t("cancel")}
      </Link>
    </div>
  );
}
