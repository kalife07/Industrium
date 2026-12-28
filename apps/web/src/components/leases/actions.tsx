import { useTranslations } from "next-intl";

import { ActionForm } from "@/components/ui/action-form";
import { Block } from "@/components/ui/block";
import type { Field } from "@/components/ui/field";
import type { Schemas } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { activateLease, cancelLease, endLease, terminateLease } from "@/lib/leases/actions";
import { possibleActions } from "@/lib/leases/options";

type Props = { lease: Schemas["LeaseOut"]; today: string };

export function Activate({ lease, today }: Props) {
  const t = useTranslations("leases");
  const chargesFrom: Field = {
    name: "chargesFrom",
    label: t("fields.chargesFrom"),
    type: "date",
    hint: t("hints.chargesFrom"),
  };
  return (
    <Block title={t("activate.title")}>
      <p className="text-slate-700">{t("activate.text")}</p>
      <ActionForm
        action={activateLease.bind(null, lease.id)}
        values={{ signedOn: lease.signedOn ?? "" }}
        fields={[
          { name: "signedOn", label: t("fields.signedOn"), type: "date" },
          // Only a lease that has started can have rent from before the app was used.
          ...(lease.startDate < today ? [chargesFrom] : []),
        ]}
        submit={t("activate.submit")}
      />
    </Block>
  );
}

/** What can't be taken back, so each one is behind a second click. */
export function ClosingActions({ lease, today }: Props) {
  const t = useTranslations("leases");
  const { canEnd, canTerminate, canCancel, isProtected } = possibleActions(lease, today);
  const reason: Field = { name: "reason", label: t("fields.reason"), type: "long" };
  const confirmation: Field[] =
    isProtected && lease.protectedEndDate
      ? [
          {
            name: "confirmProtectedPeriod",
            label: t("confirmProtected", {
              date: `\u2068${formatDate(lease.protectedEndDate)}\u2069`,
            }),
            type: "checkbox",
          },
        ]
      : [];
  const isDraft = lease.status === "DRAFT";
  return (
    <div className="flex flex-col gap-1">
      {canEnd && (
        <Closing title={t("end.open")} text={t("end.text")}>
          <ActionForm
            action={endLease.bind(null, lease.id)}
            fields={confirmation}
            submit={t("end.submit")}
            tone="danger"
          />
        </Closing>
      )}
      {canTerminate && (
        <Closing title={t("terminate.open")} text={t("terminate.text")}>
          <ActionForm
            action={terminateLease.bind(null, lease.id)}
            fields={[
              { name: "terminatedOn", label: t("terminate.date"), type: "date" },
              reason,
              ...confirmation,
            ]}
            submit={t("terminate.submit")}
            tone="danger"
          />
        </Closing>
      )}
      {canCancel && (
        <Closing
          title={t(isDraft ? "cancelLease.openDraft" : "cancelLease.open")}
          text={t(isDraft ? "cancelLease.textDraft" : "cancelLease.text")}
        >
          <ActionForm
            action={cancelLease.bind(null, lease.id)}
            fields={[reason]}
            submit={t("cancelLease.submit")}
            tone="danger"
          />
        </Closing>
      )}
    </div>
  );
}

function Closing({
  title,
  text,
  children,
}: {
  title: string;
  text: string;
  children: React.ReactNode;
}) {
  return (
    <details>
      <summary className="cursor-pointer self-start py-2 text-red-700">{title}</summary>
      <div className="flex max-w-md flex-col gap-4 pt-3 pb-5">
        <p className="text-slate-700">{text}</p>
        {children}
      </div>
    </details>
  );
}
