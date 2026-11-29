import "server-only"

import { cookies } from "next/headers"

/**
 * Which merchant the app is showing. Chosen on the profile page and kept in a cookie; falls
 * back to SAAKH_MERCHANT_ID (default the API alias "sunita"). Demo-only: real auth replaces this.
 */
export const MERCHANT_COOKIE = "saakh_merchant"
export const DEFAULT_MERCHANT_ID = process.env.SAAKH_MERCHANT_ID || "sunita"
export const WHATSAPP_MERCHANT_ID = process.env.SAAKH_WHATSAPP_MERCHANT_ID || "raju"

/** A merchant UUID or an API demo alias (lowercase letters). */
export const MERCHANT_ID_RE = /^([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|[a-z]{2,20})$/i

export async function currentMerchantId(): Promise<string> {
  const value = (await cookies()).get(MERCHANT_COOKIE)?.value
  return value && MERCHANT_ID_RE.test(value) ? value : DEFAULT_MERCHANT_ID
}
