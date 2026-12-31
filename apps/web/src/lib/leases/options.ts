import type { Schemas } from "../api";
import { names, oneOf, type Query, readPage } from "../options";

type LeaseStatus = Schemas["LeaseStatus"];

export const LEASE_STATUSES = names<LeaseStatus>({
  DRAFT: true,
  ACTIVE: true,
  ENDED: true,
  TERMINATED: true,
  CANCELLED: true,
});
export const FREQUENCIES = names<Schemas["PaymentFrequency"]>({
  MONTHLY: true,
  QUARTERLY: true,
  SEMI_ANNUAL: true,
  ANNUAL: true,
});
export const CURRENCIES = names<Schemas["Currency"]>({ USD: true, LBP: true });

/** The two languages of a contract, and the one that prevails. One choice instead of two. */
export const CONTRACT_LANGUAGES = {
  AR_FR_ar: { languagePair: "AR_FR", prevailingLanguage: "ar" },
  AR_FR_fr: { languagePair: "AR_FR", prevailingLanguage: "fr" },
  AR_EN_ar: { languagePair: "AR_EN", prevailingLanguage: "ar" },
  AR_EN_en: { languagePair: "AR_EN", prevailingLanguage: "en" },
} as const satisfies Record<string, Schemas["ContractRequest"]>;
export type ContractLanguage = keyof typeof CONTRACT_LANGUAGES;
export const CONTRACT_CHOICES = Object.keys(CONTRACT_LANGUAGES) as ContractLanguage[];

export type LeaseFilters = {
  status?: LeaseStatus;
  propertyId?: string;
  tenantId?: string;
  page: number;
};

/** A record's ID in the address, such as ?propertyId=. */
export function readId(value: Query[string]): string | undefined {
  return typeof value === "string" && /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(value)
    ? value
    : undefined;
}

/** What isn't valid is left out. */
export function readLeaseFilters(query: Query): LeaseFilters {
  return {
    status: oneOf(LEASE_STATUSES, query.status),
    propertyId: readId(query.propertyId),
    tenantId: readId(query.tenantId),
    page: readPage(query),
  };
}

/** The filters in use, without the page number. */
export function chosenLeases({
  status,
  propertyId,
  tenantId,
}: LeaseFilters): Record<string, string> {
  return {
    ...(status && { status }),
    ...(propertyId && { propertyId }),
    ...(tenantId && { tenantId }),
  };
}

/** Rent can be paid once the lease was activated, also after it has ended. */
export function canBePaid({ status }: Pick<Schemas["LeaseOut"], "status">): boolean {
  return status !== "DRAFT" && status !== "CANCELLED";
}

/** What can be done with a lease on a given day. The API checks it again. */
export function possibleActions(
  lease: Pick<
    Schemas["LeaseOut"],
    "status" | "endDate" | "startDate" | "protectedEndDate" | "hasPayments"
  >,
  today: string,
) {
  const isActive = lease.status === "ACTIVE";
  const canEnd = isActive && today >= lease.endDate;
  return {
    canEnd,
    canTerminate: isActive && !canEnd && today >= lease.startDate,
    canCancel: (isActive && !lease.hasPayments) || lease.status === "DRAFT",
    /** Ending it now needs an extra confirmation. */
    isProtected: lease.protectedEndDate !== null && today < lease.protectedEndDate,
  };
}

/** The whole payment periods without a rent of their own. A shorter last one has its own amount. */
export function freePeriods(
  lease: Pick<Schemas["LeaseOut"], "customRents" | "finalPeriodAmount">,
  charges: Schemas["PlannedCharge"][],
) {
  const whole = lease.finalPeriodAmount ? charges.slice(0, -1) : charges;
  return whole.filter(
    ({ periodStart }) =>
      !lease.customRents.some(
        ({ startDate, endDate }) => startDate <= periodStart && periodStart <= endDate,
      ),
  );
}

export type LeaseFieldName =
  | "propertyId"
  | "tenantId"
  | "startDate"
  | "endDate"
  | "isSeasonal"
  | "signedOn"
  | "rentAmount"
  | "currency"
  | "paymentFrequency"
  | "finalPeriodAmount"
  | "notes";
