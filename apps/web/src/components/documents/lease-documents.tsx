import { getTranslations } from "next-intl/server";

import { Block, LoadError } from "@/components/ui/block";
import { apiGet, attempt } from "@/lib/api";

import { FileList } from "./file-list";
import { SCAN_TYPES, Upload } from "./upload";

export async function SignedLeases({ leaseId }: { leaseId: string }) {
  const copies = await attempt(
    apiGet("/api/v1/documents", { query: { leaseId, type: "SIGNED_LEASE", pageSize: 100 } }),
  );
  if (!copies) return <LoadError />;
  const t = await getTranslations("documents");
  return (
    <Block title={t("signedLease")}>
      <FileList files={copies.data} empty={t("noSignedLease")} />
      <Upload
        target={{ type: "SIGNED_LEASE", leaseId }}
        label={t("addSignedLease")}
        accept={SCAN_TYPES}
        multiple // one photo per page
      />
    </Block>
  );
}
