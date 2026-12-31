import { getTranslations } from "next-intl/server";

import { ActionForm } from "@/components/ui/action-form";
import { linkStyle } from "@/components/ui/styles";
import { BillsForm } from "@/components/utilities/bills-form";
import { UtilityName, UtilityPlace } from "@/components/utilities/name";
import { Link } from "@/i18n/navigation";
import { apiGet, orNotFound } from "@/lib/api";
import { requireAccount } from "@/lib/auth/account";
import { deleteUtility, renameUtility } from "@/lib/utilities/actions";

export default async function UtilityPage({ params }: PageProps<"/[locale]/utilities/[id]">) {
  await requireAccount("landlord");
  const { id } = await params;
  const utility = await orNotFound(
    apiGet("/api/v1/utilities/{utility_id}", { values: { utility_id: id } }),
  );
  const t = await getTranslations("utilities");
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap gap-x-6 gap-y-2">
        <Link href="/utilities" className={linkStyle}>
          {t("back")}
        </Link>
        {utility.property && (
          <Link href={`/properties/${utility.property.id}`} className={linkStyle}>
            {t("openProperty")}
          </Link>
        )}
      </div>
      <div className="flex min-w-0 flex-col gap-2">
        <h1 className="text-2xl font-semibold wrap-anywhere">
          <UtilityName utility={utility} />
        </h1>
        <p className="wrap-anywhere text-slate-600">
          <UtilityPlace utility={utility} />
        </p>
      </div>

      <BillsForm utility={utility} section="utilities" />
      <div className="grid items-start gap-5 lg:grid-cols-2">
        <BillsForm utility={utility} section="tax" />
        <BillsForm utility={utility} section="maintenance" />
      </div>

      {utility.name && (
        <div className="flex flex-col gap-2">
          <details>
            <summary className="cursor-pointer self-start py-2 text-blue-700">
              {t("rename.open")}
            </summary>
            <div className="max-w-md pt-3">
              <ActionForm
                action={renameUtility.bind(null, id)}
                values={{ name: utility.name }}
                fields={[{ name: "name", label: t("fields.name") }]}
                submit={t("rename.submit")}
              />
            </div>
          </details>
          <details>
            <summary className="cursor-pointer py-2 text-red-700">{t("delete.open")}</summary>
            <div className="flex max-w-md flex-col gap-4 pt-3">
              <p className="text-slate-700">{t("delete.text")}</p>
              <ActionForm
                action={deleteUtility.bind(null, id)}
                submit={t("delete.confirm")}
                tone="danger"
              />
            </div>
          </details>
        </div>
      )}
    </div>
  );
}
