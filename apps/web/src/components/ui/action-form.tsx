"use client";

import { useActionState, useEffect, useRef } from "react";

import type { FormAction } from "@/lib/form";

import { type Field, FormField } from "./field";
import { buttonStyle, cardStyle, dangerButtonStyle, quietButtonStyle } from "./styles";

const TONES = { main: buttonStyle, danger: dangerButtonStyle, quiet: quietButtonStyle };

export type FieldGroup = { title: string; fields: Field[] };

/** Checked on the server, so the messages are in the language of the page. Works without JS. */
export function ActionForm({
  action,
  fields = [],
  groups = [],
  values = {},
  submit,
  tone = "main",
}: {
  action: FormAction;
  fields?: Field[];
  groups?: FieldGroup[];
  /** What the form starts with. */
  values?: Record<string, string>;
  submit: string;
  tone?: keyof typeof TONES;
}) {
  const [state, formAction, isPending] = useActionState(action, {});
  const form = useRef<HTMLFormElement>(null);
  useEffect(() => {
    // In a long form the first problem may be off the screen.
    form.current?.querySelector<HTMLElement>("[aria-invalid=true], [role=alert]")?.focus();
  }, [state]);

  if (state.done) {
    return (
      <p role="status" className="rounded-lg bg-emerald-50 p-4 text-emerald-900">
        {state.done}
      </p>
    );
  }

  const show = (field: Field) => (
    <FormField
      key={field.name}
      field={field}
      value={(state.values ?? values)[field.name]}
      error={state.fields?.[field.name]}
    />
  );
  return (
    <form ref={form} action={formAction} noValidate className="flex flex-col gap-5">
      {state.message && (
        <p role="alert" tabIndex={-1} className="rounded-lg bg-red-50 p-4 text-red-900">
          {state.message}
        </p>
      )}
      {fields.map(show)}
      {groups.map(({ title, fields: grouped }) => (
        <fieldset key={title} className={cardStyle}>
          <legend className="float-start w-full pb-4 font-semibold">{title}</legend>
          <div className="clear-both grid gap-5 sm:grid-cols-2">{grouped.map(show)}</div>
        </fieldset>
      ))}
      {state.confirm && show({ name: "confirm", label: state.confirm, type: "checkbox" })}
      <button type="submit" disabled={isPending} aria-busy={isPending} className={TONES[tone]}>
        {submit}
      </button>
      {state.saved && !isPending && (
        <p role="status" className="text-emerald-800">
          {state.saved}
        </p>
      )}
    </form>
  );
}
