import { redirect } from "next/navigation";
import type { NextRequest } from "next/server";
import type { Locale } from "next-intl";

import { getPathname } from "@/i18n/navigation";
import { apiGet, ApiError, orNotFound } from "@/lib/api";
import { requireAccount } from "@/lib/auth/account";

/** Opens the PDF through a link that lasts five minutes. It is made first if it isn't there yet. */
export async function GET(
  _: NextRequest,
  { params }: RouteContext<"/[locale]/payments/[id]/receipt">,
) {
  await requireAccount("landlord");
  const { id, locale } = await params;
  let address: string;
  try {
    const { url } = await orNotFound(
      apiGet("/api/v1/payments/{payment_id}/receipt", {
        values: { payment_id: id },
        seconds: 60, // a browser may be started to draw it
      }),
    );
    address = url;
  } catch (error) {
    if (!(error instanceof ApiError)) throw error;
    const href = { pathname: `/payments/${id}`, query: { receipt: "unavailable" } };
    address = getPathname({ href, locale: locale as Locale });
  }
  redirect(address);
}
