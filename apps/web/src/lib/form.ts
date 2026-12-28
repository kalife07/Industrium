/** What a form action gives back to the form that called it. Never contains a password. */
export type FormState = {
  /** Shown instead of the form: there is nothing more to do here. */
  done?: string;
  message?: string;
  fields?: Record<string, string>;
  values?: Record<string, string>;
};

export type FormAction = (state: FormState, form: FormData) => Promise<FormState>;

export function read(form: FormData, name: string): string {
  const value = form.get(name);
  return typeof value === "string" ? value : "";
}
