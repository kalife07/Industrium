import { useTranslations } from "next-intl";

import { quietButtonStyle } from "@/components/ui/styles";
import { signOut } from "@/lib/auth/actions";

export function SignOutButton() {
  const t = useTranslations("navigation");
  return (
    <form action={signOut}>
      <button type="submit" className={quietButtonStyle}>
        {t("signOut")}
      </button>
    </form>
  );
}
