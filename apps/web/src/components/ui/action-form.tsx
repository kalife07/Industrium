"use client";

import { useActionState } from "react";

import type { FormAction } from "@/lib/auth/form";

import { buttonStyle } from "./styles";

export type Field = {
  name: string;
  label: string;
  type?: "text" | "email" | "password" | "tel";
  autoComplete: string;
  hint?: string;
};

/** Checked on the server, so the messages are in the language of the page. Works without JS. */
export function ActionForm({
  action,
  fields = [],
  submit,
}: {
  action: FormAction;
  fields?: Field[];
  submit: string;
}) {
  const [state, formAction, isPending] = useActionState(action, {});
  if (state.done) {
    return (
      <p role="status" className="rounded-lg bg-emerald-50 p-4 text-emerald-900">
        {state.done}
      </p>
    );
  }

  return (
    <form action={formAction} noValidate className="flex flex-col gap-5">
      {state.message && (
        <p role="alert" className="rounded-lg bg-red-50 p-4 text-red-900">
          {state.message}
        </p>
      )}
      {fields.map(({ name, label, type = "text", autoComplete, hint }) => {
        const error = state.fields?.[name];
        const isLatin = type !== "text"; // emails, phones and passwords read left to right
        return (
          <div key={name} className="flex flex-col gap-1.5">
            <label htmlFor={name} className="font-medium">
              {label}
            </label>
            <input
              id={name}
              name={name}
              type={type}
              autoComplete={autoComplete}
              dir={isLatin ? "ltr" : "auto"}
              defaultValue={state.values?.[name]}
              aria-invalid={error ? true : undefined}
              aria-describedby={error || hint ? `${name}-note` : undefined}
              className="min-h-12 rounded-lg border border-slate-300 px-3 text-base text-start focus:border-blue-700 focus:outline-2 focus:outline-blue-700 aria-invalid:border-red-700"
            />
            {(error || hint) && (
              <p
                id={`${name}-note`}
                className={error ? "text-sm text-red-700" : "text-sm text-slate-600"}
              >
                {error ?? hint}
              </p>
            )}
          </div>
        );
      })}
      <button type="submit" disabled={isPending} aria-busy={isPending} className={buttonStyle}>
        {submit}
      </button>
    </form>
  );
}
