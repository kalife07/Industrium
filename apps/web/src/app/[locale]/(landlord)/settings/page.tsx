import type { Locale } from "next-intl";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";

import { ExchangeRates } from "@/components/settings/rates";
import { ActionForm } from "@/components/ui/action-form";
import { Block, Loading } from "@/components/ui/block";
import { routing } from "@/i18n/routing";
import { apiGet } from "@/lib/api";
import { requireAccount } from "@/lib/auth/account";
import { readPage } from "@/lib/options";
import { saveOrganization } from "@/lib/settings/actions";

export default async function SettingsPage({
  params,
  searchParams,
}: PageProps<"/[locale]/settings">) {
  await requireAccount("landlord");
  const locale = (await params).locale as Locale;
  const page = readPage(await searchParams);
  const t = await getTranslations("settings");
  const languages = await getTranslations("language");
  const { name, nameAr, phone, address, defaultLocale } = await apiGet(
    "/api/v1/organizations/current",
  );
  return (
    <div className="flex flex-col gap-5">
      <h1 className="text-2xl font-semibold">{t("title")}</h1>
      <div className="grid items-start gap-5 lg:grid-cols-2">
        <Suspense key={page} fallback={<Loading height="h-80" label={t("loading")} />}>
          <ExchangeRates page={page} locale={locale} />
        </Suspense>
        <Block title={t("agency.title")}>
          <p className="text-slate-700">{t("agency.text")}</p>
          <ActionForm
            action={saveOrganization}
            values={{
              name,
              nameAr: nameAr ?? "",
              phone: phone ?? "",
              address: address ?? "",
              defaultLocale,
            }}
            fields={[
              { name: "name", label: t("agency.name") },
              { name: "nameAr", label: t("agency.nameAr"), hint: t("agency.nameArHint") },
              { name: "phone", label: t("agency.phone"), type: "tel" },
              { name: "address", label: t("agency.address") },
              {
                name: "defaultLocale",
                label: t("agency.defaultLocale"),
                type: "select",
                options: routing.locales.map((value) => ({ value, label: languages(value) })),
              },
            ]}
            submit={t("save")}
          />
        </Block>
      </div>
    </div>
  );
}
