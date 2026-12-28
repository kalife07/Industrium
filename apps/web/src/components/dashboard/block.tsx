import { useTranslations } from "next-intl";

import { cardStyle } from "@/components/ui/styles";

export function Block({
  title,
  aside,
  children,
}: {
  title: string;
  aside?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <section className={`${cardStyle} flex min-w-0 flex-col gap-4`}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-semibold">{title}</h2>
        {aside}
      </div>
      {children}
    </section>
  );
}

export function Loading({ height, label }: { height: string; label: string }) {
  return (
    <div role="status" className={`${cardStyle} ${height} motion-safe:animate-pulse`}>
      <span className="sr-only">{label}</span>
    </div>
  );
}

/** One part could not be loaded. The others stay usable. */
export function LoadError() {
  const t = useTranslations("dashboard");
  return (
    <p role="alert" className={`${cardStyle} text-slate-700`}>
      {t("loadError")}
    </p>
  );
}
