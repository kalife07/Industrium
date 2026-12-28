import "server-only";

import { createServerClient, type CookieMethodsServer } from "@supabase/ssr";
import { cookies, headers } from "next/headers";

import { visitorAddress } from "./auth/visitor";
import { env } from "./env";

/**
 * Which key to use. Supabase limits attempts per address, and to it they all come from our server.
 * It accepts the visitor's address instead, but only together with the secret key.
 */
function access(headers: Headers) {
  const header = env.visitorIpHeader();
  const address = header && visitorAddress(headers, header);
  return address
    ? { key: env.supabaseSecretKey(), headers: { "Sb-Forwarded-For": address } }
    : { key: env.supabaseKey(), headers: undefined };
}

/**
 * Supabase Auth, called from the server only: browser code can never read the session. The rest of
 * the client is left out on purpose, because with the secret key it could open everything.
 */
export function createAuth(cookieMethods: CookieMethodsServer, requestHeaders: Headers) {
  const { key, headers } = access(requestHeaders);
  return createServerClient(env.supabaseUrl(), key, {
    cookies: cookieMethods,
    cookieOptions: {
      name: "session",
      httpOnly: true,
      sameSite: "lax",
      secure: env.siteUrl().startsWith("https:"),
    },
    global: { headers },
  }).auth;
}

/** For pages and server actions. */
export async function getAuth() {
  const store = await cookies();
  return createAuth(
    {
      getAll: () => store.getAll(),
      setAll: (changes) => {
        try {
          for (const { name, value, options } of changes) store.set(name, value, options);
        } catch {
          // Pages can't set cookies. proxy.ts has already refreshed the session for them.
        }
      },
    },
    await headers(),
  );
}
