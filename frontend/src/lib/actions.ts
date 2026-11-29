"use server"

/**
 * Server Actions: the only way the merchant app changes anything. Each one calls a Saakh API
 * command (API/app/saakh/routes.py). The API enforces the product rules; inputs are checked
 * here first so bad input never leaves the server.
 *
 * - Saakh never moves money. `handOffToLender` only records the merchant's choice.
 * - Drafts (reminders, reorders, expiry offers) go out only from an explicit merchant tap.
 */
import { refresh } from "next/cache"
import { cookies } from "next/headers"
import { apiPost, type PostOutcome } from "@/lib/api/client"
import { currentMerchantId, MERCHANT_COOKIE, MERCHANT_ID_RE, WHATSAPP_MERCHANT_ID } from "@/lib/merchant"

export type ActionResult = { ok: true } | { ok: false; error: "invalid" | "not_allowed" | "unavailable" }

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const isId = (v: unknown): v is string => typeof v === "string" && UUID_RE.test(v)
const enc = encodeURIComponent

async function run(post: () => Promise<PostOutcome>): Promise<ActionResult> {
  try {
    const outcome = await post()
    if (outcome === "invalid") return { ok: false, error: "invalid" }
    if (outcome !== "ok") return { ok: false, error: "not_allowed" }
    refresh()
    return { ok: true }
  } catch (error) {
    console.error("[saakh] action failed", error)
    return { ok: false, error: "unavailable" }
  }
}

export async function confirmBill(billId: string, lineQty: Record<string, number>): Promise<ActionResult> {
  if (!isId(billId)) return { ok: false, error: "invalid" }
  const lines: Record<string, number> = {}
  for (const [lineId, qty] of Object.entries(lineQty)) {
    if (!isId(lineId)) return { ok: false, error: "invalid" }
    if (!Number.isInteger(qty) || qty < 0 || qty > 10_000) return { ok: false, error: "invalid" }
    lines[lineId] = qty
  }
  return run(() => apiPost(`/purchase-bills/${enc(billId)}/confirm`, { lines }))
}

export async function addKhataEntry(_prev: ActionResult | null, formData: FormData): Promise<ActionResult> {
  const customerName = String(formData.get("customerName") ?? "").trim()
  const amount = Number(formData.get("amount"))
  const source = formData.get("source") === "voice" ? "voice" : "tap"
  if (!customerName || customerName.length > 60) return { ok: false, error: "invalid" }
  if (!Number.isInteger(amount) || amount <= 0 || amount > 1_00_000) return { ok: false, error: "invalid" }
  const merchantId = await currentMerchantId()
  return run(() => apiPost(`/merchants/${enc(merchantId)}/khata/entries`, { customerName, amount, source }))
}

export async function sendKhataReminder(entryId: string): Promise<ActionResult> {
  if (!isId(entryId)) return { ok: false, error: "invalid" }
  return run(() => apiPost(`/khata-entries/${enc(entryId)}/reminders`))
}

export async function sendReorderDraft(draftId: string): Promise<ActionResult> {
  if (!isId(draftId)) return { ok: false, error: "invalid" }
  return run(() => apiPost(`/reorder-drafts/${enc(draftId)}/send`))
}

export async function sendExpiryOffer(stockItemId: string): Promise<ActionResult> {
  if (!isId(stockItemId)) return { ok: false, error: "invalid" }
  return run(() => apiPost(`/stock-items/${enc(stockItemId)}/expiry-offer`))
}

export async function acknowledgeFakePayment(alertId: string): Promise<ActionResult> {
  if (!isId(alertId)) return { ok: false, error: "invalid" }
  return run(() => apiPost(`/fake-payment-alerts/${enc(alertId)}/acknowledge`))
}

export async function recordCashSales(_prev: ActionResult | null, formData: FormData): Promise<ActionResult> {
  const amount = Number(formData.get("amount"))
  if (!Number.isInteger(amount) || amount < 0 || amount > 1_00_00_000) return { ok: false, error: "invalid" }
  const merchantId = await currentMerchantId()
  return run(() => apiPost(`/merchants/${enc(merchantId)}/cash-sales`, { amount }))
}

/** Records the hand-off only. The lender's own journey opens in a new tab; no money moves here. */
export async function handOffToLender(offerId: string): Promise<ActionResult> {
  if (!isId(offerId)) return { ok: false, error: "invalid" }
  return run(() => apiPost(`/loan-offers/${enc(offerId)}/handoff`))
}

export async function turnOnEligibilityAlerts(): Promise<ActionResult> {
  return run(() => apiPost(`/merchants/${enc(WHATSAPP_MERCHANT_ID)}/eligibility-alerts`))
}

/** Demo profile switcher: show the app as another merchant. Not authentication. */
export async function selectMerchant(merchantId: string): Promise<ActionResult> {
  if (!MERCHANT_ID_RE.test(merchantId)) return { ok: false, error: "invalid" }
  ;(await cookies()).set(MERCHANT_COOKIE, merchantId, {
    path: "/",
    httpOnly: true,
    sameSite: "lax",
    maxAge: 60 * 60 * 24 * 30,
  })
  refresh()
  return { ok: true }
}
