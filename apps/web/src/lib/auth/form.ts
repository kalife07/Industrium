/** What a form action gives back to the form that called it. Never contains a password. */
export type FormState = {
  /** Shown instead of the form: there is nothing more to do here. */
  done?: string;
  message?: string;
  fields?: Record<string, string>;
  values?: Record<string, string>;
};

export type FormAction = (state: FormState, form: FormData) => Promise<FormState>;

// Also set in supabase/config.jsonc.
export const MIN_PASSWORD_LENGTH = 8;

/** Only catches typing mistakes. The confirmation email is the real check. */
export function isEmail(text: string): boolean {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(text);
}
