import "server-only"

import { connection } from "next/server"
import type { DataSource, Envelope } from "@/types/api"

/**
 * Server-side client for the FastAPI backend.
 *
 * - SAAKH_API_URL (server-only) points at the API. Unset → fixtures only.
 * - SAAKH_FIXTURE_FALLBACK=false turns off the offline fallback (use in staging to catch API bugs).
 * - The browser never calls the API directly: pages fetch on the server, mutations go through
 *   Server Actions. No API base URL, token or merchant id is exposed to client JS.
 */
const API_BASE_URL = process.env.SAAKH_API_URL?.replace(/\/+$/, "") || null
const FIXTURE_FALLBACK = process.env.SAAKH_FIXTURE_FALLBACK !== "false"
const TIMEOUT_MS = Number(process.env.SAAKH_API_TIMEOUT_MS ?? 4000)

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number | null
  ) {
    super(message)
    this.name = "ApiError"
  }
}

function isEnvelope<T>(body: unknown): body is Envelope<T> {
  return typeof body === "object" && body !== null && "data" in body && "source" in body
}

async function request<T>(method: "GET" | "POST", path: string, body?: unknown): Promise<Envelope<T> | null> {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers: { Accept: "application/json", ...(body ? { "Content-Type": "application/json" } : {}) },
    body: body ? JSON.stringify(body) : undefined,
    cache: "no-store",
    signal: AbortSignal.timeout(TIMEOUT_MS),
  })
  if (res.status === 404) return null
  if (!res.ok) throw new ApiError(`${method} ${path} → ${res.status}`, res.status)
  const json: unknown = await res.json()
  return isEnvelope<T>(json) ? json : { data: json as T, source: "local_mock" satisfies DataSource }
}

/**
 * GET a view. Money data must be fresh, so this always runs at request time
 * (wrap the caller in <Suspense> with a skeleton). Returns null on 404.
 */
export async function apiGet<T>(path: string, fixture: () => T | null): Promise<Envelope<T> | null> {
  await connection()
  if (API_BASE_URL) {
    try {
      return await request<T>("GET", path)
    } catch (error) {
      if (!FIXTURE_FALLBACK) throw error
      console.warn(`[saakh] API unavailable for GET ${path}; serving fixtures.`, error)
    }
  }
  const data = fixture()
  return data === null ? null : { data, source: "fixture" }
}

/** POST a command. Falls back to the fixture mutation so the demo keeps working offline. */
export async function apiPost(path: string, body: unknown, fixture: () => boolean): Promise<boolean> {
  if (API_BASE_URL) {
    try {
      await request("POST", path, body)
      return true
    } catch (error) {
      if (!FIXTURE_FALLBACK) throw error
      console.warn(`[saakh] API unavailable for POST ${path}; using fixtures.`, error)
    }
  }
  return fixture()
}
