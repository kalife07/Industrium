import Form from "next/form";
import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";

import { Loading } from "@/components/ui/block";
import { FormField } from "@/components/ui/field";
import { PageTitle } from "@/components/ui/page-title";
import { buttonStyle, quietButtonStyle } from "@/components/ui/styles";
import { UtilityList } from "@/components/utilities/list";
import { getPathname, Link } from "@/i18n/navigation";
import { requireAccount } from "@/lib/auth/account";
import { readUtilityFilters } from "@/lib/utilities/options";

export default async function UtilitiesPage({
  params,
  searchParams,
}: PageProps<"/[locale]/utilities">) {
  await requireAccount("landlord");
  const locale = (await params).locale as Locale;
  const filters = readUtilityFilters(await searchParams);
  const t = await getTranslations("utilities");
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <PageTitle title={t("title")} intro={t("intro")} />
        <Link href="/utilities/new" className={buttonStyle}>
          {t("add")}
        </Link>
      </div>
      <Form
        action={getPathname({ href: "/utilities", locale })}
        className="flex flex-wrap items-end gap-4"
      >
        <div className="min-w-0 grow basis-60 sm:max-w-md">
          <FormField field={{ name: "q", label: t("search") }} value={filters.q} />
        </div>
        <button type="submit" className={quietButtonStyle}>
          {t("apply")}
        </button>
      </Form>
      <Suspense
        key={JSON.stringify(filters)}
        fallback={<Loading height="h-64" label={t("loading")} />}
      >
        <UtilityList filters={filters} locale={locale} />
      </Suspense>
    </div>
  );
}
