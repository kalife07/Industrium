import Form from "next/form";
import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";

import { TenantList } from "@/components/tenants/list";
import { Loading } from "@/components/ui/block";
import { ChoiceLinks } from "@/components/ui/choice-links";
import { FormField } from "@/components/ui/field";
import { buttonStyle, quietButtonStyle } from "@/components/ui/styles";
import { getPathname, Link } from "@/i18n/navigation";
import { requireAccount } from "@/lib/auth/account";
import { chosenTenants, readTenantFilters } from "@/lib/tenants/options";

export default async function TenantsPage({
  params,
  searchParams,
}: PageProps<"/[locale]/tenants">) {
  await requireAccount("landlord");
  const locale = (await params).locale as Locale;
  const filters = readTenantFilters(await searchParams);
  const t = await getTranslations("tenants");
  const choice = (archived: boolean) => ({
    value: String(archived),
    label: t(archived ? "archived" : "notArchived"),
    query: chosenTenants({ ...filters, archived }),
  });
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">{t("title")}</h1>
        <Link href="/tenants/new" className={buttonStyle}>
          {t("add")}
        </Link>
      </div>
      <Form
        action={getPathname({ href: "/tenants", locale })}
        className="flex flex-wrap items-end gap-4"
      >
        <div className="min-w-0 grow basis-60 sm:max-w-md">
          <FormField field={{ name: "q", label: t("search") }} value={filters.q} />
        </div>
        {filters.archived && <input type="hidden" name="archived" value="true" />}
        <button type="submit" className={quietButtonStyle}>
          {t("apply")}
        </button>
      </Form>
      <ChoiceLinks
        label={t("show")}
        pathname="/tenants"
        current={String(filters.archived)}
        choices={[choice(false), choice(true)]}
      />
      <Suspense
        key={JSON.stringify(filters)}
        fallback={<Loading height="h-64" label={t("loading")} />}
      >
        <TenantList filters={filters} locale={locale} />
      </Suspense>
    </div>
  );
}
