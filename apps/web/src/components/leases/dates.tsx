import { useTranslations } from "next-intl";

import { formatDate } from "@/lib/format";

/** "01/01/2027 to 31/12/2027". */
export function Dates({ start, end }: { start: string; end: string }) {
  const t = useTranslations("leases");
  return t.rich("dates", {
    start: formatDate(start),
    end: formatDate(end),
    n: (chunks) => <bdi className="whitespace-nowrap">{chunks}</bdi>,
  });
}
