import { useLocale } from "next-intl";

import { linkStyle } from "@/components/ui/styles";
import { getPathname } from "@/i18n/navigation";
import type { Schemas } from "@/lib/api";

import { DeleteDocument } from "./delete-document";

/** Files that are opened one by one, each through its own short link. */
export function FileList({
  files,
  empty,
  describe,
}: {
  files: Schemas["DocumentOut"][];
  empty: string;
  describe?: (file: Schemas["DocumentOut"]) => string;
}) {
  const locale = useLocale();
  if (files.length === 0) return <p className="text-slate-600">{empty}</p>;
  return (
    <ul className="divide-y divide-slate-200">
      {files.map((file) => (
        <li key={file.id} className="flex flex-wrap items-start justify-between gap-x-4 py-1">
          <div className="min-w-0 py-2 wrap-anywhere">
            {/* Not a <Link>: it would be opened in advance, and each opening makes a new link. */}
            <a
              href={getPathname({ href: `/documents/${file.id}/open`, locale })}
              target="_blank"
              rel="noreferrer"
              className={linkStyle}
            >
              <bdi>{file.fileName}</bdi>
            </a>
            {describe && <p className="pt-1 text-sm text-slate-600">{describe(file)}</p>}
          </div>
          <DeleteDocument id={file.id} name={file.fileName} />
        </li>
      ))}
    </ul>
  );
}
