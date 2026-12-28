import { getTranslations } from "next-intl/server";

import { Block, LoadError } from "@/components/ui/block";
import { apiGet, attempt } from "@/lib/api";
import { ID_TYPES } from "@/lib/tenants/options";

import { FileList } from "./file-list";
import { SCAN_TYPES, Upload } from "./upload";

export async function IdCopies({ tenantId }: { tenantId: string }) {
  const copies = await attempt(apiGet("/api/v1/documents", { query: { tenantId, pageSize: 100 } }));
  if (!copies) return <LoadError />;
  const t = await getTranslations("documents");
  const types = await getTranslations("idDocumentType");
  return (
    <Block title={t("idCopies")}>
      <p className="text-sm text-slate-600">{t("idCopiesNote")}</p>
      <FileList
        files={copies.data}
        empty={t("noIdCopies")}
        describe={({ type }) =>
          type === "ID_CARD" || type === "PASSPORT" ? types(type) : t("other")
        }
      />
      <div className="flex flex-wrap items-start gap-3">
        {ID_TYPES.map((type) => (
          <Upload
            key={type}
            target={{ type, tenantId }}
            label={t(type === "ID_CARD" ? "addIdCard" : "addPassport")}
            accept={SCAN_TYPES}
            multiple // both sides of an ID card
          />
        ))}
      </div>
    </Block>
  );
}
