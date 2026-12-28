import { useLocale, useTranslations } from "next-intl";

import { LanguageLinks } from "./language-links";

export function LanguageSwitcher() {
  const t = useTranslations("language");
  return (
    <LanguageLinks
      current={useLocale()}
      label={t("label")}
      names={{ ar: t("ar"), fr: t("fr"), en: t("en") }}
    />
  );
}
