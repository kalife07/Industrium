import { useId } from "react";

import { LAST_DATE } from "@/lib/dates";

export type Field = {
  name: string;
  label: string;
  type?:
    | "text"
    | "email"
    | "password"
    | "tel"
    | "decimal"
    | "integer"
    | "date"
    | "select"
    | "checkbox"
    | "long";
  autoComplete?: string;
  hint?: string;
  /** For "select". */
  options?: { value: string; label: string }[];
  /** Offered while typing. Anything else can still be typed. */
  suggestions?: string[];
};

const inputStyle =
  "min-h-12 w-full rounded-lg border border-slate-300 bg-white px-3 text-base text-start focus:border-blue-700 focus:outline-2 focus:outline-blue-700 aria-invalid:border-red-700";
const LEFT_TO_RIGHT = ["email", "password", "tel", "decimal", "integer", "date"];
const KEYBOARD = { decimal: "decimal", integer: "numeric" } as const;

export function FormField({
  field: { name, label, type = "text", autoComplete = "off", hint, options, suggestions },
  value,
  error,
}: {
  field: Field;
  value?: string;
  error?: string;
}) {
  const id = useId(); // two forms on a page may have a field with the same name
  const note = error ?? hint;
  const shared = {
    id,
    name,
    "aria-invalid": error ? (true as const) : undefined,
    "aria-describedby": note ? `${id}-note` : undefined,
  };
  const noteLine = note && (
    <p id={`${id}-note`} className={`text-sm ${error ? "text-red-700" : "text-slate-600"}`}>
      {note}
    </p>
  );

  if (type === "checkbox") {
    return (
      <div className="flex flex-col gap-1.5">
        <label className="flex min-h-12 items-center gap-3 font-medium">
          <input
            {...shared}
            // React keeps the first default after a form is sent, so a new one needs a new input.
            key={value}
            type="checkbox"
            defaultChecked={value === "on"}
            className="size-5 accent-blue-700"
          />
          {label}
        </label>
        {noteLine}
      </div>
    );
  }

  return (
    <div className={`flex min-w-0 flex-col gap-1.5 ${type === "long" ? "sm:col-span-2" : ""}`}>
      <label htmlFor={id} className="font-medium">
        {label}
      </label>
      {type === "select" ? (
        <select {...shared} key={value} defaultValue={value ?? ""} className={inputStyle}>
          {options?.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      ) : type === "long" ? (
        <textarea
          {...shared}
          rows={4}
          dir="auto"
          defaultValue={value}
          className={`${inputStyle} py-2.5`}
        />
      ) : (
        <input
          {...shared}
          type={type === "decimal" || type === "integer" ? "text" : type}
          inputMode={type === "decimal" || type === "integer" ? KEYBOARD[type] : undefined}
          autoComplete={autoComplete}
          max={type === "date" ? LAST_DATE : undefined}
          list={suggestions?.length ? `${id}-list` : undefined}
          dir={LEFT_TO_RIGHT.includes(type) ? "ltr" : "auto"}
          defaultValue={value}
          className={inputStyle}
        />
      )}
      {suggestions && suggestions.length > 0 && (
        <datalist id={`${id}-list`}>
          {suggestions.map((suggestion) => (
            <option key={suggestion} value={suggestion} />
          ))}
        </datalist>
      )}
      {noteLine}
    </div>
  );
}
