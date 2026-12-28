// Also set in supabase/config.jsonc.
export const MIN_PASSWORD_LENGTH = 8;

/** Only catches typing mistakes. The confirmation email is the real check. */
export function isEmail(text: string): boolean {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(text);
}
