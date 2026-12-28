import { isIP } from "node:net";

/**
 * The visitor's own address, from the header that the hosting company writes it in. Only that
 * header can be trusted: a visitor can send any other one. Where a header lists several
 * addresses, the nearest server wrote the last.
 */
export function visitorAddress(headers: Headers, name: string): string | null {
  const address = headers.get(name)?.split(",").at(-1)?.trim() ?? "";
  return isIP(address) ? address : null;
}
