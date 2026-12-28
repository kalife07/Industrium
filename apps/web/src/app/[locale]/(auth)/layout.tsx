import { useTranslations } from "next-intl";

import { LanguageSwitcher } from "@/components/language-switcher";
import { Link } from "@/i18n/navigation";

export default function AuthLayout({ children }: LayoutProps<"/[locale]">) {
  const t = useTranslations("app");
  return (
    <div className="mx-auto flex min-h-dvh max-w-md flex-col gap-8 px-5 py-8">
      <header className="flex items-center justify-between gap-4">
        <Link href="/" className="text-lg font-semibold">
          {t("name")}
        </Link>
        <LanguageSwitcher />
      </header>
      <main className="flex flex-col gap-6">{children}</main>
    </div>
  );
}
