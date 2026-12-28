"use client";

import { Link, usePathname } from "@/i18n/navigation";

export type NavigationItem = { href: string; label: string };

export function Navigation({ label, items }: { label: string; items: NavigationItem[] }) {
  const pathname = usePathname();
  return (
    <nav aria-label={label} className="mx-auto flex max-w-6xl gap-6 overflow-x-auto px-5">
      {items.map(({ href, label: text }) => {
        const isOpen = pathname === href || pathname.startsWith(`${href}/`);
        return (
          <Link
            key={href}
            href={href}
            aria-current={isOpen ? "page" : undefined}
            className="inline-flex min-h-12 items-center border-b-2 border-transparent whitespace-nowrap text-slate-600 hover:text-slate-900 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-blue-700 aria-[current]:border-blue-700 aria-[current]:font-semibold aria-[current]:text-slate-900"
          >
            {text}
          </Link>
        );
      })}
    </nav>
  );
}
