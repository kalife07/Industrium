import { useTranslations } from "next-intl";
import { setRequestLocale } from "next-intl/server";
import { use } from "react";

import { LanguageSwitcher } from "@/components/language-switcher";
import { buttonStyle, quietButtonStyle } from "@/components/ui/styles";
import { Link } from "@/i18n/navigation";
import type { Locale } from "@/i18n/routing";

export default function HomePage({ params }: PageProps<"/[locale]">) {
  setRequestLocale(use(params).locale as Locale);
  const t = useTranslations("app");
  const signIn = useTranslations("signIn");
  const signUp = useTranslations("signUp");
  return (
    <main className="mx-auto flex min-h-dvh max-w-xl flex-col justify-center gap-6 px-6">
      <h1 className="text-3xl font-semibold">{t("name")}</h1>
      <p className="text-lg text-slate-600">{t("description")}</p>
      <div className="flex flex-wrap gap-3">
        {/* Someone already signed in is sent on to their dashboard. */}
        <Link href="/dashboard" className={buttonStyle}>
          {signIn("title")}
        </Link>
        <Link href="/sign-up" className={quietButtonStyle}>
          {signUp("title")}
        </Link>
      </div>
      <LanguageSwitcher />
    </main>
  );
}
