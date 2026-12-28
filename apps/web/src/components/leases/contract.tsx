import { useTranslations } from "next-intl";
import { useLocale } from "next-intl";

import { ActionForm } from "@/components/ui/action-form";
import { Block } from "@/components/ui/block";
import { linkStyle } from "@/components/ui/styles";
import { getPathname } from "@/i18n/navigation";
import type { Schemas } from "@/lib/api";
import { createContract } from "@/lib/leases/actions";
import { CONTRACT_CHOICES } from "@/lib/leases/options";

export function Contract({ lease }: { lease: Schemas["LeaseOut"] }) {
  const t = useTranslations("leases.contract");
  const choose = useTranslations("form")("choose");
  const locale = useLocale();
  const { contractDocumentId: documentId, languagePair, prevailingLanguage } = lease;
  const isDraft = lease.status === "DRAFT";
  if (!isDraft && !documentId) return null;
  return (
    <Block title={t("title")}>
      {isDraft && <p className="text-slate-700">{t("text")}</p>}
      <p className="rounded bg-amber-100 px-3 py-2 text-sm text-amber-950">{t("draft")}</p>
      {documentId ? (
        // Not a <Link>: it would be opened in advance.
        <a
          href={getPathname({ href: `/documents/${documentId}/open`, locale })}
          target="_blank"
          rel="noreferrer"
          className={`${linkStyle} self-start`}
        >
          {t("open")}
        </a>
      ) : (
        <p className="text-slate-600">{t("none")}</p>
      )}
      {isDraft && (
        <ActionForm
          action={createContract.bind(null, lease.id)}
          values={{ languages: languagePair ? `${languagePair}_${prevailingLanguage}` : "" }}
          fields={[
            {
              name: "languages",
              label: t("languages"),
              type: "select",
              options: [
                { value: "", label: choose },
                ...CONTRACT_CHOICES.map((value) => ({ value, label: t(value) })),
              ],
            },
          ]}
          submit={t("create")}
        />
      )}
    </Block>
  );
}
