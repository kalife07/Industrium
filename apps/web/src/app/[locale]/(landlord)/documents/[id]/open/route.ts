import { redirect } from "next/navigation";
import type { NextRequest } from "next/server";

import { apiGet, orNotFound } from "@/lib/api";
import { requireAccount } from "@/lib/auth/account";

/** Opens a file through a link that lasts five minutes, made only after the API allowed it. */
export async function GET(
  _: NextRequest,
  { params }: RouteContext<"/[locale]/documents/[id]/open">,
) {
  await requireAccount("landlord");
  const { id } = await params;
  const { url } = await orNotFound(
    apiGet("/api/v1/documents/{document_id}/download-url", { values: { document_id: id } }),
  );
  redirect(url);
}
