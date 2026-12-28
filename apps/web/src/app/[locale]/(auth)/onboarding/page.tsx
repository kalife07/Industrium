import { getTranslations } from "next-intl/server";

import { SignOutButton } from "@/components/sign-out-button";
import { ActionForm } from "@/components/ui/action-form";
import { PageTitle } from "@/components/ui/page-title";
import { requireAccount } from "@/lib/auth/account";
import { createOrganization } from "@/lib/auth/actions";

export default async function OnboardingPage() {
  await requireAccount("setup");
  const t = await getTranslations("onboarding");
  const form = await getTranslations("form");
  return (
    <>
      <PageTitle title={t("title")} intro={t("intro")} />
      <ActionForm
        action={createOrganization}
        submit={t("submit")}
        fields={[
          {
            name: "name",
            label: t("name"),
            hint: t("nameHint"),
            autoComplete: "organization",
          },
          { name: "fullName", label: t("fullName"), autoComplete: "name" },
          {
            name: "phone",
            label: t("phone"),
            type: "tel",
            hint: form("phoneHint"),
            autoComplete: "tel",
          },
        ]}
      />
      <SignOutButton />
    </>
  );
}
