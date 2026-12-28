import "server-only";

// Read when needed, not at start, so `next build` works without them.
function required(name: string): string {
  const value = process.env[name];
  if (!value) throw new Error(`${name} is not set. See apps/web/.env.example.`);
  return value;
}

export const env = {
  siteUrl: () => required("SITE_URL"),
  apiUrl: () => required("API_URL"),
  supabaseUrl: () => required("SUPABASE_URL"),
  supabaseKey: () => required("SUPABASE_PUBLISHABLE_KEY"),
};
