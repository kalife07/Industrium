import type { Schemas } from "../api";

type Caza = Schemas["Caza"];
type PropertyStatus = Schemas["PropertyStatus"];
type PropertyType = Schemas["PropertyType"];

/** `all` must name every value the API knows, or it doesn't compile. */
const names = <T extends string>(all: Record<T, true>) => Object.keys(all) as T[];

export const PROPERTY_TYPES = names<PropertyType>({
  APARTMENT: true,
  CHALET: true,
  OFFICE: true,
  RETAIL: true,
});
export const PROPERTY_STATUSES = names<PropertyStatus>({
  VACANT: true,
  RENTED: true,
  UNDER_RENOVATION: true,
});
/** RENTED comes from the lease. */
export const CHOSEN_STATUSES = ["VACANT", "UNDER_RENOVATION"] as const;

export const CAZAS = names<Caza>({
  BEIRUT: true,
  BAABDA: true,
  ALEY: true,
  CHOUF: true,
  METN: true,
  KESERWAN: true,
  JBEIL: true,
  TRIPOLI: true,
  ZGHARTA: true,
  KOURA: true,
  BATROUN: true,
  BSHARRI: true,
  MINIEH_DANNIEH: true,
  AKKAR: true,
  ZAHLE: true,
  WEST_BEKAA: true,
  RACHAYA: true,
  BAALBEK: true,
  HERMEL: true,
  SIDON: true,
  TYRE: true,
  JEZZINE: true,
  NABATIEH: true,
  BINT_JBEIL: true,
  MARJAYOUN: true,
  HASBAYA: true,
});

export function oneOf<T extends string>(allowed: readonly T[], value: unknown): T | undefined {
  return allowed.find((option) => option === value);
}

export type PropertyFilters = {
  q?: string;
  status?: PropertyStatus;
  type?: PropertyType;
  caza?: Caza;
  page: number;
};

/** From the address bar, so anything can be in there. What isn't valid is left out. */
export function readFilters(query: Record<string, string | string[] | undefined>): PropertyFilters {
  const page = Number(query.page);
  const words = typeof query.q === "string" ? query.q.trim().slice(0, 200) : "";
  return {
    q: words || undefined,
    status: oneOf(PROPERTY_STATUSES, query.status),
    type: oneOf(PROPERTY_TYPES, query.type),
    caza: oneOf(CAZAS, query.caza),
    page: Number.isInteger(page) && page >= 1 && page <= 100_000 ? page : 1,
  };
}
