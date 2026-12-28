/** `all` must name every value the API knows, or it doesn't compile. */
export const names = <T extends string>(all: Record<T, true>) => Object.keys(all) as T[];

export function oneOf<T extends string>(allowed: readonly T[], value: unknown): T | undefined {
  return allowed.find((option) => option === value);
}

/** What the address bar holds, so anything can be in there. */
export type Query = Record<string, string | string[] | undefined>;

export function readPage({ page }: Query): number {
  const number = Number(page);
  return Number.isInteger(number) && number >= 1 && number <= 100_000 ? number : 1;
}

export function readWords({ q }: Query): string | undefined {
  return (typeof q === "string" && q.trim().slice(0, 200)) || undefined;
}
