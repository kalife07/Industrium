"use client";

import { useTranslations } from "next-intl";
import { useRef, useState } from "react";

import { quietButtonStyle } from "@/components/ui/styles";
import { finishUpload, startUpload, type UploadTarget } from "@/lib/documents/actions";

type Problem = { file: string; text: string };

/** The file goes straight to storage. It doesn't pass through our own servers twice. */
function send(url: string, file: File, onProgress: (share: number) => void): Promise<boolean> {
  return new Promise((resolve) => {
    const request = new XMLHttpRequest(); // fetch can't report progress
    request.open("PUT", url);
    request.setRequestHeader("Content-Type", file.type);
    request.upload.onprogress = ({ loaded, total }) => onProgress(loaded / total);
    request.onload = () => resolve(request.status >= 200 && request.status < 300);
    request.onerror = request.onabort = () => resolve(false);
    request.send(file);
  });
}

export function Uploader({
  target,
  label,
  accept,
  multiple = false,
}: {
  target: UploadTarget;
  label: string;
  accept: string;
  multiple?: boolean;
}) {
  const t = useTranslations("documents");
  const tryLater = useTranslations("form")("tryLater");
  const input = useRef<HTMLInputElement>(null);
  const [current, setCurrent] = useState<{ name: string; percent: number } | null>(null);
  const [problems, setProblems] = useState<Problem[]>([]);

  async function upload(file: File): Promise<string | null> {
    const show = (share: number) =>
      setCurrent({ name: file.name, percent: Math.round(share * 100) });
    show(0);
    const { name, type, size } = file;
    const started = await startUpload(target, { name, type, size });
    if ("problem" in started) return started.problem;
    if (!(await send(started.url, file, show))) return t("problems.connection");
    return finishUpload(target.type, started.documentId);
  }

  async function uploadAll(files: File[]) {
    setProblems([]);
    // One after the other: on a slow connection, several at once would all fail together.
    for (const file of files) {
      const text = await upload(file).catch(() => tryLater);
      if (text) setProblems((before) => [...before, { file: file.name, text }]);
    }
    setCurrent(null);
    if (input.current) input.current.value = ""; // so the same file can be chosen again
  }

  return (
    <div className="flex flex-col gap-3">
      <label
        className={`${quietButtonStyle} cursor-pointer self-start has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-blue-700 has-disabled:cursor-default has-disabled:opacity-60`}
      >
        {label}
        <input
          ref={input}
          type="file"
          accept={accept}
          multiple={multiple}
          disabled={current !== null}
          onChange={(event) => void uploadAll([...(event.target.files ?? [])])}
          className="sr-only"
        />
      </label>
      <div role="status">
        {current && (
          <p className="text-sm wrap-anywhere text-slate-700">
            {t.rich(current.percent < 100 ? "uploading" : "checking", {
              name: current.name,
              percent: current.percent,
              n: (chunks) => <bdi>{chunks}</bdi>,
            })}
          </p>
        )}
      </div>
      {problems.length > 0 && (
        <ul role="alert" className="flex flex-col gap-2 rounded-lg bg-red-50 p-4 text-red-900">
          {problems.map(({ file, text }, index) => (
            <li key={index} className="wrap-anywhere">
              <bdi className="font-medium">{file}</bdi>: {text}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
