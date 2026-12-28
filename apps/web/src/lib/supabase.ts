import "server-only";

import { createServerClient, type CookieMethodsServer } from "@supabase/ssr";
import { cookies } from "next/headers";

import { env } from "./env";

/** Supabase Auth, called from the server only: browser code can never read the session. */
export function createSupabase(cookieMethods: CookieMethodsServer) {
  return createServerClient(env.supabaseUrl(), env.supabaseKey(), {
    cookies: cookieMethods,
    cookieOptions: {
      name: "session",
      httpOnly: true,
      sameSite: "lax",
      secure: env.siteUrl().startsWith("https:"),
    },
  });
}

/** For pages and server actions. */
export async function getSupabase() {
  const store = await cookies();
  return createSupabase({
    getAll: () => store.getAll(),
    setAll: (changes) => {
      try {
        for (const { name, value, options } of changes) store.set(name, value, options);
      } catch {
        // Pages can't set cookies. proxy.ts has already refreshed the session for them.
      }
    },
  });
}
