import { getTranslations } from "next-intl/server";

import { Link } from "@/i18n/navigation";
import { routing, type Locale } from "@/i18n/routing";

export async function LanguageSwitcher({ current }: { current: Locale }) {
  const t = await getTranslations("language");

  return (
    <nav aria-label={t("label")} className="flex gap-4">
      {routing.locales.map((locale) => (
        <Link
          key={locale}
          href="/"
          locale={locale}
          lang={locale}
          aria-current={locale === current ? "true" : undefined}
          className="py-2 text-slate-600 underline-offset-4 hover:underline aria-[current]:font-semibold aria-[current]:text-slate-900"
        >
          {t(locale)}
        </Link>
      ))}
    </nav>
  );
}
