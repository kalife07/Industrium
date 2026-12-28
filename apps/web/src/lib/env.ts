import "server-only";

// Read when needed, not at start, so `next build` works without them.
function required(name: string): string {
  const value = process.env[name];
  if (!value) throw new Error(`${name} is not set. See apps/web/.env.example.`);
  return value;
}

export const env = {
  /** Vercel fills in the address of the site by itself. */
  siteUrl: () => {
    const online = process.env.VERCEL_PROJECT_PRODUCTION_URL;
    return online ? `https://${online}` : required("SITE_URL");
  },
  apiUrl: () => required("API_URL"),
  supabaseUrl: () => required("SUPABASE_URL"),
  supabaseKey: () => required("SUPABASE_PUBLISHABLE_KEY"),
  /** Vercel writes the visitor's address in this header, over whatever the visitor sent. */
  visitorIpHeader: () => (process.env.VERCEL ? "x-forwarded-for" : undefined),
  /** Opens everything. Only for passing on the visitor's address at sign-in. */
  supabaseSecretKey: () => required("SUPABASE_SECRET_KEY"),
};
