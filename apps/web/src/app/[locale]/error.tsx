"use client";

import { useTranslations } from "next-intl";
import { useEffect } from "react";

import { buttonStyle } from "@/components/ui/styles";

export default function ErrorPage({ error, retry }: { error: unknown; retry: () => void }) {
  const t = useTranslations("error");
  useEffect(() => console.error(error), [error]);
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col items-start justify-center gap-4 px-5">
      <h1 className="text-2xl font-semibold">{t("title")}</h1>
      <p className="text-slate-600">{t("text")}</p>
      <button type="button" onClick={retry} className={buttonStyle}>
        {t("retry")}
      </button>
    </main>
  );
}
