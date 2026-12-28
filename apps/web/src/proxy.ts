import type { CookieMethodsServer } from "@supabase/ssr";
import createMiddleware from "next-intl/middleware";
import type { NextRequest, NextResponse } from "next/server";

import { routing } from "./i18n/routing";
import { createAuth } from "./lib/supabase";

const withLocale = createMiddleware(routing);

/** Chooses the language and keeps the session fresh. It decides nothing about access. */
export default async function proxy(request: NextRequest): Promise<NextResponse> {
  const applyToResponse: ((response: NextResponse) => void)[] = [];

  if (request.cookies.getAll().some(({ name }) => name.startsWith("session"))) {
    const cookies: CookieMethodsServer = {
      getAll: () => request.cookies.getAll(),
      setAll: (changes, headers) => {
        // The page about to be rendered must see the new session too.
        for (const { name, value } of changes) request.cookies.set(name, value);
        applyToResponse.push((response) => {
          for (const { name, value, options } of changes)
            response.cookies.set(name, value, options);
          for (const [name, value] of Object.entries(headers)) response.headers.set(name, value);
        });
      },
    };
    await createAuth(cookies, request.headers).getClaims(); // renews the session if it has expired
  }

  const response = withLocale(request);
  for (const apply of applyToResponse) apply(response);
  return response;
}

export const config = {
  // Every page, but not Next.js internals or files with an extension.
  matcher: "/((?!_next|.*\\..*).*)",
};
