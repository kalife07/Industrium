"use server";

import { refresh } from "next/cache";
import { getTranslations } from "next-intl/server";

import { apiDelete, ApiError, apiPost, type Schemas } from "../api";
import type { FormState } from "../form";

export type NewFile = { name: string; type: string; size: number };
export type UploadTarget = Pick<
  Schemas["UploadRequest"],
  "type" | "propertyId" | "tenantId" | "leaseId"
>;
type DocumentType = Schemas["DocumentType"];
type Started = { documentId: string; url: string } | { problem: string };

/** The API checks everything again: whatever the browser sends here is only a request. */
export async function startUpload(target: UploadTarget, file: NewFile): Promise<Started> {
  try {
    const { documentId, uploadUrl } = await apiPost("/api/v1/documents/upload-url", {
      type: target.type,
      propertyId: target.propertyId,
      tenantId: target.tenantId,
      leaseId: target.leaseId,
      fileName: file.name.slice(0, 200),
      mimeType: file.type,
      sizeBytes: file.size,
    });
    return { documentId, url: uploadUrl };
  } catch (error) {
    return { problem: await explain(error, target.type) };
  }
}

/** Returns what is wrong with the file, or null when it was accepted. */
export async function finishUpload(type: DocumentType, documentId: string): Promise<string | null> {
  try {
    await apiPost("/api/v1/documents/{document_id}/complete", undefined, {
      values: { document_id: documentId },
      seconds: 60, // a large scan is read, checked and stored again
    });
  } catch (error) {
    return explain(error, type);
  }
  refresh();
  return null;
}

export async function deleteDocument(id: string): Promise<FormState> {
  try {
    await apiDelete("/api/v1/documents/{document_id}", { document_id: id });
  } catch (error) {
    if (!(error instanceof ApiError && error.code === "NOT_FOUND")) {
      return { message: await explain(error) };
    }
  }
  refresh();
  return {};
}

async function explain(error: unknown, type?: DocumentType): Promise<string> {
  if (!(error instanceof ApiError)) throw error;
  const t = await getTranslations("documents.problems");
  switch (error.detail("reason") || error.code) {
    case "FILE_TYPE_NOT_ALLOWED":
    case "WRONG_TYPE":
      return t(type === "PROPERTY_MAP" ? "mapType" : "type");
    case "FILE_TOO_LARGE":
    case "TOO_LARGE":
      return t("size");
    case "DAMAGED":
      return t("damaged");
    case "TOO_MANY_PIXELS":
      return t("pixels");
    default:
      return (await getTranslations("form"))("tryLater");
  }
}
