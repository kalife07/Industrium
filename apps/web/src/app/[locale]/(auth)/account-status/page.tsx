import { getTranslations } from "next-intl/server";

import { SignOutButton } from "@/components/sign-out-button";
import { PageTitle } from "@/components/ui/page-title";
import { requireAccount } from "@/lib/auth/account";

const TEXT = {
  suspended: "suspended",
  "organization-suspended": "organizationSuspended",
  tenant: "tenant",
  admin: "admin",
} as const;

export default async function AccountStatusPage() {
  const { situation } = await requireAccount(
    "suspended",
    "organization-suspended",
    "tenant",
    "admin",
  );
  const t = await getTranslations("accountStatus");
  return (
    <>
      <PageTitle title={t(`${TEXT[situation]}.title`)} intro={t(`${TEXT[situation]}.text`)} />
      <SignOutButton />
    </>
  );
}
