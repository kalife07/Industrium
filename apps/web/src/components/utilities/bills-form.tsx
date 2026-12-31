import { useTranslations } from "next-intl";

import { ActionForm } from "@/components/ui/action-form";
import { Block } from "@/components/ui/block";
import type { Field } from "@/components/ui/field";
import type { Schemas } from "@/lib/api";
import { withoutZeros } from "@/lib/digits";
import { CURRENCIES } from "@/lib/leases/options";
import { saveBills } from "@/lib/utilities/actions";
import { type BillName, type Section, SECTIONS } from "@/lib/utilities/options";

/** One of the three parts of a property's page, saved by itself. */
export function BillsForm({
  utility,
  section,
}: {
  utility: Schemas["UtilityOut"];
  section: Section;
}) {
  const t = useTranslations("utilities");
  const currencies = useTranslations("leases.currencies");
  const isTicked = section === "utilities";
  const amountAndCurrency = (name: BillName): Field[] => [
    {
      name: `${name}Amount`,
      label: t("fields.amount"),
      type: "decimal",
      hint: isTicked ? undefined : t("hints.optional"),
    },
    {
      name: `${name}Currency`,
      label: t("fields.currency"),
      type: "select",
      options: CURRENCIES.map((value) => ({ value, label: currencies(value) })),
    },
  ];
  const values = SECTIONS[section].flatMap((name) => {
    const bill = utility[name];
    return [
      [name, bill ? "on" : ""],
      [`${name}Amount`, bill ? withoutZeros(bill.amount) : ""],
      [`${name}Currency`, bill?.currency ?? "USD"],
    ];
  });
  return (
    <Block title={t(`sections.${section}`)}>
      <ActionForm
        action={saveBills.bind(null, utility.id, section)}
        values={Object.fromEntries(values) as Record<string, string>}
        fields={isTicked ? [] : SECTIONS[section].flatMap(amountAndCurrency)}
        groups={
          isTicked
            ? SECTIONS.utilities.map((name) => ({
                title: t(`bills.${name}`),
                onlyIf: { name, label: t(`fields.${name}`), type: "checkbox" },
                fields: amountAndCurrency(name),
              }))
            : []
        }
        submit={t("save")}
      />
    </Block>
  );
}
