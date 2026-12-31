import { useTranslations } from "next-intl";

import { ActionForm } from "@/components/ui/action-form";
import { Block } from "@/components/ui/block";
import type { Schemas } from "@/lib/api";
import { saveLeaseNotes } from "@/lib/leases/actions";

/** Only for the landlord. A draft has them in its own form, so they are changed there. */
export function Notes({ lease: { id, status, notes } }: { lease: Schemas["LeaseOut"] }) {
  const t = useTranslations("leases");
  const isDraft = status === "DRAFT";
  if (isDraft && !notes) return null;
  return (
    <Block title={t("groups.notes")}>
      {notes && (
        <p dir="auto" className="wrap-anywhere whitespace-pre-line">
          {notes}
        </p>
      )}
      {!isDraft && (
        <details>
          <summary className="cursor-pointer self-start py-2 text-blue-700">
            {t("notes.open")}
          </summary>
          <div className="pt-3">
            <ActionForm
              action={saveLeaseNotes.bind(null, id)}
              values={{ notes: notes ?? "" }}
              fields={[
                { name: "notes", label: t("fields.notes"), type: "long", hint: t("hints.notes") },
              ]}
              submit={t("notes.submit")}
            />
          </div>
        </details>
      )}
    </Block>
  );
}
