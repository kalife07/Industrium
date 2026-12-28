import "server-only";

import { getLocale } from "next-intl/server";
import { cache } from "react";

import { redirect } from "@/i18n/navigation";

import { apiGet, ApiError, type Schemas } from "../api";

export type Account =
  | { situation: "signed-out" | "setup" | "suspended" }
  | { situation: "organization-suspended" | "tenant" | "admin"; me: Schemas["Me"] }
  | {
      situation: "landlord";
      me: Schemas["Me"] & { organization: Schemas["MyOrganization"] };
    };
type Situation = Account["situation"];

const HOME: Record<Situation, string> = {
  "signed-out": "/sign-in",
  setup: "/onboarding",
  landlord: "/dashboard",
  suspended: "/account-status",
  "organization-suspended": "/account-status",
  tenant: "/account-status", // until the tenant portal exists (phase 5g)
  admin: "/account-status",
};

const REFUSED: Record<string, "signed-out" | "setup" | "suspended"> = {
  NOT_AUTHENTICATED: "signed-out",
  ACCOUNT_SETUP_REQUIRED: "setup",
  ACCOUNT_SUSPENDED: "suspended",
};

/** Asked once per page. The API decides; this only chooses which page to show. */
export const getAccount = cache(async (): Promise<Account> => {
  let me: Schemas["Me"];
  try {
    me = await apiGet("/api/v1/me");
  } catch (error) {
    const situation = error instanceof ApiError ? REFUSED[error.code] : undefined;
    if (situation) return { situation };
    throw error;
  }
  const { organization } = me;
  if (me.role === "TENANT") return { situation: "tenant", me };
  if (me.role === "ADMIN" || !organization) return { situation: "admin", me };
  if (organization.status === "SUSPENDED") return { situation: "organization-suspended", me };
  return { situation: "landlord", me: { ...me, organization } };
});

/** Sends the visitor to the page for their situation, unless this one is meant for it. */
export async function requireAccount<S extends Situation>(
  ...allowed: S[]
): Promise<Extract<Account, { situation: S }>> {
  const account = await getAccount();
  if (!(allowed as Situation[]).includes(account.situation)) {
    redirect({ href: HOME[account.situation], locale: await getLocale() });
  }
  return account as Extract<Account, { situation: S }>;
}
