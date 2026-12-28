"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { Link, usePathname } from "@/i18n/navigation";
import { routing, type Locale } from "@/i18n/routing";

type Props = { current: Locale; label: string; names: Record<Locale, string> };

function Links({ current, label, names }: Props) {
  const pathname = usePathname();
  const query = useSearchParams().toString();

  return (
    <nav aria-label={label} className="flex gap-4 text-sm">
      {routing.locales.map((locale) => (
        <Link
          key={locale}
          href={query ? `${pathname}?${query}` : pathname}
          locale={locale}
          lang={locale}
          aria-current={locale === current ? "true" : undefined}
          className="py-2 text-slate-600 underline-offset-4 hover:underline aria-[current]:font-semibold aria-[current]:text-slate-900"
        >
          {names[locale]}
        </Link>
      ))}
    </nav>
  );
}

/** Stays on the same page, including its filters. */
export function LanguageLinks(props: Props) {
  return (
    <Suspense fallback={<div className="h-9" />}>
      <Links {...props} />
    </Suspense>
  );
}
