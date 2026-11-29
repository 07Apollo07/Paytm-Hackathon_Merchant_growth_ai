import "server-only"

import { connection } from "next/server"
import type { Envelope } from "@/types/api"

/**
 * Server-side client for the Saakh API (FastAPI). The browser never calls the API directly:
 * pages fetch on the server, mutations go through Server Actions.
 *
 * - SAAKH_API_URL (required, server-only): e.g. http://localhost:8000/api
 * - SAAKH_API_TIMEOUT_MS (optional): default 8000
 */
const TIMEOUT_MS = Number(process.env.SAAKH_API_TIMEOUT_MS ?? 8000)

function baseUrl(): string {
  const url = process.env.SAAKH_API_URL?.replace(/\/+$/, "")
  if (!url) throw new ApiError("SAAKH_API_URL is not set", null)
  return url
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number | null
  ) {
    super(message)
    this.name = "ApiError"
  }
}

async function request(method: "GET" | "POST", path: string, body?: unknown, timeoutMs = TIMEOUT_MS): Promise<Response> {
  return fetch(`${baseUrl()}${path}`, {
    method,
    headers: { Accept: "application/json", ...(body !== undefined ? { "Content-Type": "application/json" } : {}) },
    body: body !== undefined ? JSON.stringify(body) : undefined,
    cache: "no-store",
    signal: AbortSignal.timeout(timeoutMs),
  })
}

/**
 * GET a view. Money data must be fresh, so this always runs at request time
 * (wrap the caller in <Suspense> with a skeleton). Returns null on 404; throws on other errors.
 * `timeoutMs` overrides the default for slow calls (AI agents).
 */
export async function apiGet<T>(path: string, timeoutMs?: number): Promise<Envelope<T> | null> {
  await connection()
  const res = await request("GET", path, undefined, timeoutMs)
  if (res.status === 404) return null
  if (!res.ok) throw new ApiError(`GET ${path} → ${res.status}`, res.status)
  return (await res.json()) as Envelope<T>
}

export type PostOutcome = "ok" | "not_allowed" | "invalid" | "not_found"

/** POST a command. 409 = a product rule said no; 422 = bad input; 404 = unknown id. */
export async function apiPost(path: string, body: unknown = {}): Promise<PostOutcome> {
  const res = await request("POST", path, body)
  if (res.ok) return "ok"
  if (res.status === 409) return "not_allowed"
  if (res.status === 422) return "invalid"
  if (res.status === 404) return "not_found"
  throw new ApiError(`POST ${path} → ${res.status}`, res.status)
}

/** POST a command that answers with data (cart pricing, checkout, photo reading). Same status mapping. */
export async function apiPostData<T>(path: string, body: unknown = {}): Promise<{ outcome: PostOutcome; data: T | null }> {
  const res = await request("POST", path, body)
  if (res.ok) return { outcome: "ok", data: ((await res.json()) as Envelope<T>).data }
  if (res.status === 409) return { outcome: "not_allowed", data: null }
  if (res.status === 422) return { outcome: "invalid", data: null }
  if (res.status === 404) return { outcome: "not_found", data: null }
  throw new ApiError(`POST ${path} → ${res.status}`, res.status)
}
