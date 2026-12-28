"use client";

import { Fragment, useActionState, useEffect, useRef } from "react";

import { type Field, FormField } from "@/components/ui/field";
import { Facts } from "@/components/ui/facts";
import { buttonStyle, cardStyle, quietButtonStyle } from "@/components/ui/styles";
import type { PaymentState } from "@/lib/payments/options";

import { PaidPeriods, type PeriodLabels } from "./paid-periods";

type Labels = PeriodLabels & {
  check: string;
  checkTitle: string;
  nothingOwed: string;
  credit: string;
  record: string;
  change: string;
};

/** Two steps: fill in, then see what it pays before recording it. Works without JS. */
export function PaymentForm({
  action,
  fields,
  rateField,
  rentIsInLbp,
  values,
  labels,
}: {
  action: (state: PaymentState, form: FormData) => Promise<PaymentState>;
  fields: Field[];
  /** Shown after the currency, once LBP is involved. */
  rateField: Field;
  rentIsInLbp: boolean;
  values: Record<string, string>;
  labels: Labels;
}) {
  const [state, formAction, isPending] = useActionState(action, {});
  const form = useRef<HTMLFormElement>(null);
  const { check, message, fields: problems = {}, values: sent } = state;
  useEffect(() => {
    form.current
      ?.querySelector<HTMLElement>("[aria-invalid=true], [role=alert], [data-check]")
      ?.focus();
  }, [state]);

  const alert = message && (
    <p role="alert" tabIndex={-1} className="rounded-lg bg-red-50 p-4 text-red-900">
      {message}
    </p>
  );
  if (check) {
    return (
      <form ref={form} action={formAction} className={`${cardStyle} flex flex-col gap-5`}>
        {alert}
        <h2 data-check tabIndex={-1} className="font-semibold focus:outline-none">
          {labels.checkTitle}
        </h2>
        <Facts facts={check.facts} />
        {check.periods.length > 0 ? (
          <PaidPeriods periods={check.periods} labels={labels} />
        ) : (
          <p>{labels.nothingOwed}</p>
        )}
        {check.credit && <Facts facts={[[labels.credit, check.credit]]} />}
        {Object.entries(sent ?? {}).map(([name, value]) => (
          <input key={name} type="hidden" name={name} value={value} />
        ))}
        <div className="flex flex-wrap gap-3">
          <button
            name="step"
            value="record"
            disabled={isPending}
            aria-busy={isPending}
            className={buttonStyle}
          >
            {labels.record}
          </button>
          <button name="step" value="change" disabled={isPending} className={quietButtonStyle}>
            {labels.change}
          </button>
        </div>
      </form>
    );
  }

  const show = (field: Field) => (
    <FormField
      key={field.name}
      field={field}
      value={(sent ?? values)[field.name]}
      error={problems[field.name]}
    />
  );
  return (
    <form ref={form} action={formAction} noValidate className="group flex flex-col gap-5">
      {alert}
      <div className={`${cardStyle} grid gap-5 sm:grid-cols-2`}>
        {fields.map((field) =>
          field.name === "currency" ? (
            <Fragment key={field.name}>
              {show(field)}
              {/* By CSS, so it also appears before the page's JavaScript has loaded. */}
              <div
                className={
                  rentIsInLbp ? "contents" : "hidden group-has-[option[value=LBP]:checked]:contents"
                }
              >
                {show(rateField)}
              </div>
            </Fragment>
          ) : (
            show(field)
          ),
        )}
      </div>
      {state.confirm && (
        <FormField
          field={{ name: "confirm", label: state.confirm, type: "checkbox" }}
          error={problems.confirm}
        />
      )}
      <button
        name="step"
        value="check"
        disabled={isPending}
        aria-busy={isPending}
        className={buttonStyle}
      >
        {labels.check}
      </button>
    </form>
  );
}
