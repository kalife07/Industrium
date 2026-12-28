import { useTranslations } from "next-intl";

import { ActionForm } from "@/components/ui/action-form";
import { deleteDocument } from "@/lib/documents/actions";

export function DeleteDocument({ id, name }: { id: string; name: string }) {
  const t = useTranslations("documents");
  return (
    <details className="text-sm">
      <summary className="cursor-pointer py-2 text-red-700" aria-label={t("deleteNamed", { name })}>
        {t("delete")}
      </summary>
      <div className="pt-2">
        <ActionForm
          action={deleteDocument.bind(null, id)}
          submit={t("deleteConfirm")}
          tone="danger"
        />
      </div>
    </details>
  );
}
