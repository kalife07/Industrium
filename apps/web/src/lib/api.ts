import "server-only";

import type { components, paths } from "@industrium/api-client";

import { env } from "./env";
import { getSupabase } from "./supabase";

export type Schemas = components["schemas"];

type Method = "get" | "post" | "patch";
type Json<T> = T extends { content: { "application/json": infer Body } } ? Body : never;
type PathsWith<M extends Method> = {
  [P in keyof paths]: paths[P][M] extends { responses: object } ? P : never;
}[keyof paths];
type Success<P extends keyof paths, M extends Method> = paths[P][M] extends {
  responses: infer Responses;
}
  ? Json<Responses[keyof Responses & (200 | 201)]>
  : never;
type Query<P extends keyof paths> = paths[P]["get"] extends { parameters: { query?: infer Q } }
  ? NonNullable<Q>
  : never;
type RequestBody<P extends keyof paths, M extends Method> = paths[P][M] extends {
  requestBody: infer Body;
}
  ? Json<Body>
  : never;

/** An error answer from the API, or `API_UNAVAILABLE` when there was no usable answer. */
export class ApiError extends Error {
  constructor(
    readonly code: string,
    readonly fields: { field: string; code: string }[] = [],
  ) {
    super(code);
    this.name = "ApiError";
  }
}

async function send(method: Method, path: string, body?: unknown): Promise<unknown> {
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
      },
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: "no-store",
      signal: AbortSignal.timeout(10_000),
    });
    answer = await response.json();
  } catch (error) {
    console.error(`${method} ${path} failed:`, error instanceof Error ? error.message : error);
    throw new ApiError("API_UNAVAILABLE");
  }
  if (response.ok) return answer;
  const { code, details } = answer as Schemas["ErrorResponse"];
  throw new ApiError(code, details?.fields as ApiError["fields"] | undefined);
}

export async function apiGet<P extends PathsWith<"get">>(
  path: P,
  query?: Query<P>,
): Promise<Success<P, "get">> {
  const params = new URLSearchParams();
  for (const [name, value] of Object.entries(query ?? {})) {
    if (value !== undefined && value !== null) params.set(name, String(value));
  }
  return (await send("get", params.size ? `${path}?${params}` : path)) as Success<P, "get">;
}

export async function apiPost<P extends PathsWith<"post">>(
  path: P,
  body: RequestBody<P, "post">,
): Promise<Success<P, "post">> {
  return (await send("post", path, body)) as Success<P, "post">;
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
