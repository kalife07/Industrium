import type { Schemas } from "../api";
import { names, oneOf, type Query, readPage, readWords } from "../options";

type Caza = Schemas["Caza"];
type PropertyStatus = Schemas["PropertyStatus"];
type PropertyType = Schemas["PropertyType"];

export const PROPERTY_TYPES = names<PropertyType>({
  APARTMENT: true,
  CHALET: true,
  OFFICE: true,
  RETAIL: true,
  AGRICULTURE: true,
  INDUSTRIAL: true,
  RECREATIONAL: true,
  SPORT: true,
  RESTAURANT: true,
  SHOWROOM: true,
  WAREHOUSE: true,
  CAR_DEALER: true,
  CAR_SERVICE: true,
  DRIVING_SCHOOL: true,
  VACANT: true,
  NOT_FOR_RENT: true,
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

export type PropertyFilters = {
  q?: string;
  status?: PropertyStatus;
  type?: PropertyType;
  caza?: Caza;
  page: number;
};

/** What isn't valid is left out. */
export function readFilters(query: Query): PropertyFilters {
  return {
    q: readWords(query),
    status: oneOf(PROPERTY_STATUSES, query.status),
    type: oneOf(PROPERTY_TYPES, query.type),
    caza: oneOf(CAZAS, query.caza),
    page: readPage(query),
  };
}

/** The filters in use, without the page number. */
export function chosen(filters: PropertyFilters): Record<string, string> {
  const { q, status, type, caza } = filters;
  return Object.fromEntries(
    Object.entries({ q, status, type, caza }).filter(
      (entry): entry is [string, string] => entry[1] !== undefined,
    ),
  );
}

export type Building = { name: string; caza: Caza; city: string };

export function readBuilding(query: Query): Building | null {
  const { name, city } = query;
  const caza = oneOf(CAZAS, query.caza);
  if (typeof name !== "string" || typeof city !== "string" || !name || !city || !caza) return null;
  return { name: name.slice(0, 200), caza, city: city.slice(0, 200) };
}

export function buildingLink({ name, caza, city }: Building, filters?: PropertyFilters) {
  const query = { ...(filters && chosen(filters)), name, caza, city };
  return { pathname: "/properties/building", query };
}
