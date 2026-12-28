import { useTranslations } from "next-intl";

import { PageTitle } from "@/components/ui/page-title";
import { linkStyle } from "@/components/ui/styles";
import { Link } from "@/i18n/navigation";

export default function NotFoundPage() {
  const t = useTranslations("notFound");
  return (
    <div className="flex flex-col items-start gap-4">
      <PageTitle title={t("title")} intro={t("text")} />
      <Link href="/dashboard" className={linkStyle}>
        {t("back")}
      </Link>
    </div>
  );
}
