import "server-only";

import type { components, paths } from "@industrium/api-client";

import { notFound } from "next/navigation";

import { env } from "./env";
import { getSupabase } from "./supabase";

export type Schemas = components["schemas"];

type Method = "get" | "post" | "patch" | "delete";
type Json<T> = T extends { content: { "application/json": infer Body } } ? Body : never;
type PathsWith<M extends Method> = {
  [P in keyof paths]: paths[P][M] extends { responses: object } ? P : never;
}[keyof paths];
type Success<P extends keyof paths, M extends Method> = paths[P][M] extends {
  responses: infer Responses;
}
  ? Json<Responses[keyof Responses & (200 | 201)]>
  : never;
type PathValues<P extends keyof paths, M extends Method> = paths[P][M] extends {
  parameters: { path: infer Values extends Record<string, string> };
}
  ? Values
  : Record<string, never>;
type Query<P extends keyof paths> = paths[P]["get"] extends { parameters: { query?: infer Q } }
  ? NonNullable<Q>
  : never;
type RequestBody<P extends keyof paths, M extends Method> = paths[P][M] extends {
  requestBody: infer Body;
}
  ? Json<Body>
  : undefined;

/** An error answer from the API, or `API_UNAVAILABLE` when there was no usable answer. */
export class ApiError extends Error {
  constructor(
    readonly code: string,
    /** Different for each code. See docs/api.md. */
    readonly details: Record<string, unknown> = {},
  ) {
    super(code);
    this.name = "ApiError";
  }

  /** Of `VALIDATION_ERROR`. */
  get fields(): { field: string; code: string }[] {
    return Array.isArray(this.details.fields)
      ? (this.details.fields as { field: string; code: string }[])
      : [];
  }

  /** A detail that is a list of texts, or an empty list. */
  list(name: string): string[] {
    const value = this.details[name];
    return Array.isArray(value) ? value.filter((one) => typeof one === "string") : [];
  }

  /** A detail that is a text, such as a date, or "" when there is none. */
  detail(name: string): string {
    const value = this.details[name];
    return typeof value === "string" ? value : "";
  }
}

type SendOptions = {
  body?: unknown;
  /** How long to wait for the answer. */
  seconds?: number;
  /** The same for each try of one request, so it is carried out only once. */
  idempotencyKey?: string;
};

async function send(
  method: Method,
  path: string,
  { body, seconds = 10, idempotencyKey }: SendOptions = {},
): Promise<unknown> {
  const { data } = await (await getSupabase()).auth.getSession();
  if (!data.session) throw new ApiError("NOT_AUTHENTICATED");

  let response: Response;
  let answer: unknown;
  try {
    response = await fetch(env.apiUrl() + path, {
      method: method.toUpperCase(),
      headers: {
        Authorization: `Bearer ${data.session.access_token}`,
        ...(body !== undefined && { "Content-Type": "application/json" }),
        ...(idempotencyKey && { "Idempotency-Key": idempotencyKey }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: "no-store",
      signal: AbortSignal.timeout(seconds * 1000),
    });
    answer = response.status === 204 ? undefined : await response.json();
  } catch (error) {
    console.error(`${method} ${path} failed:`, error instanceof Error ? error.message : error);
    throw new ApiError("API_UNAVAILABLE");
  }
  if (response.ok) return answer;
  const { code, details } = answer as Schemas["ErrorResponse"];
  throw new ApiError(code, details);
}

function fill(path: string, values: Record<string, string> = {}): string {
  return path.replace(/\{(\w+)\}/g, (_, name: string) => encodeURIComponent(values[name] ?? ""));
}

export async function apiGet<P extends PathsWith<"get">>(
  path: P,
  {
    query,
    values,
    seconds,
  }: { query?: Query<P>; values?: PathValues<P, "get">; seconds?: number } = {},
): Promise<Success<P, "get">> {
  const params = new URLSearchParams();
  for (const [name, value] of Object.entries(query ?? {})) {
    if (value !== undefined && value !== null) params.set(name, String(value));
  }
  const address = fill(path, values);
  return (await send("get", params.size ? `${address}?${params}` : address, {
    seconds,
  })) as Success<P, "get">;
}

export async function apiPost<P extends PathsWith<"post">>(
  path: P,
  body: RequestBody<P, "post">,
  { values, ...options }: { values?: PathValues<P, "post"> } & Omit<SendOptions, "body"> = {},
): Promise<Success<P, "post">> {
  return (await send("post", fill(path, values), { body, ...options })) as Success<P, "post">;
}

export async function apiPatch<P extends PathsWith<"patch">>(
  path: P,
  values: PathValues<P, "patch">,
  body: RequestBody<P, "patch">,
): Promise<Success<P, "patch">> {
  return (await send("patch", fill(path, values), { body })) as Success<P, "patch">;
}

export async function apiDelete<P extends PathsWith<"delete">>(
  path: P,
  values: PathValues<P, "delete">,
): Promise<void> {
  await send("delete", fill(path, values));
}

/** For a page about one record: shows "not found" if it doesn't exist or the address is wrong. */
export async function orNotFound<T>(request: Promise<T>): Promise<T> {
  try {
    return await request;
  } catch (error) {
    if (error instanceof ApiError && ["NOT_FOUND", "VALIDATION_ERROR"].includes(error.code)) {
      notFound();
    }
    throw error;
  }
}

/** All pages of a list, for example to choose from. */
export async function everyPage<T>(
  getPage: (page: { page: number; pageSize: number }) => Promise<{
    data: T[];
    meta: Schemas["PageMeta"];
  }>,
): Promise<T[]> {
  const pageSize = 100;
  const first = await getPage({ page: 1, pageSize });
  const others = Math.ceil(first.meta.total / pageSize) - 1;
  const rest = await Promise.all(
    Array.from({ length: Math.max(0, others) }, (_, index) =>
      getPage({ page: index + 2, pageSize }),
    ),
  );
  return [first, ...rest].flatMap(({ data }) => data);
}

/** For a part of a page that shows its own error instead of breaking the whole page. */
export async function attempt<T>(request: Promise<T>): Promise<T | null> {
  try {
    return await request;
  } catch (error) {
    if (error instanceof ApiError) return null;
    throw error;
  }
}
