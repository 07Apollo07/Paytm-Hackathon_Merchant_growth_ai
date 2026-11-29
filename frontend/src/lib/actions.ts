"use server"

/**
 * Server Actions: the only way the merchant app changes anything.
 *
 * Product rules enforced here and on the API:
 * - Saakh never moves money. No action pays, refunds or books a loan. `handOffToLender`
 *   only records that the merchant chose to continue on the lender's own journey.
 * - Drafts (reminders, reorders, discount messages) go out only from an explicit merchant tap.
 * - Inputs are validated here; the API validates again.
 */
import { refresh } from "next/cache"
import * as mock from "@/lib/mock-api/views"
import { apiPost } from "@/lib/api/client"
import { MERCHANT_ID, WHATSAPP_MERCHANT_ID } from "@/lib/api/queries"

export type ActionResult = { ok: true } | { ok: false; error: "invalid" | "not_allowed" | "unavailable" }

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const isId = (v: unknown): v is string => typeof v === "string" && UUID_RE.test(v)
const enc = encodeURIComponent

async function run(post: () => Promise<boolean>): Promise<ActionResult> {
  try {
    const ok = await post()
    if (!ok) return { ok: false, error: "not_allowed" }
    refresh()
    return { ok: true }
  } catch (error) {
    console.error("[saakh] action failed", error)
    return { ok: false, error: "unavailable" }
  }
}

export async function confirmBill(billId: string, lineQty: Record<string, number>): Promise<ActionResult> {
  if (!isId(billId)) return { ok: false, error: "invalid" }
  const clean: Record<string, number> = {}
  for (const [lineId, qty] of Object.entries(lineQty)) {
    if (typeof lineId !== "string" || lineId.length > 80) return { ok: false, error: "invalid" }
    if (!Number.isInteger(qty) || qty < 0 || qty > 10_000) return { ok: false, error: "invalid" }
    clean[lineId] = qty
  }
  return run(() =>
    apiPost(`/bills/${enc(billId)}/confirm`, { lines: clean }, () => mock.confirmBill(billId, clean))
  )
}

export async function addKhataEntry(_prev: ActionResult | null, formData: FormData): Promise<ActionResult> {
  const customerName = String(formData.get("customerName") ?? "").trim()
  const amount = Number(formData.get("amount"))
  if (!customerName || customerName.length > 60) return { ok: false, error: "invalid" }
  if (!Number.isInteger(amount) || amount <= 0 || amount > 1_00_000) return { ok: false, error: "invalid" }
  return run(() =>
    apiPost(`/merchants/${enc(MERCHANT_ID)}/khata/entries`, { customerName, amount }, () =>
      mock.addKhataEntry(customerName, amount)
    )
  )
}

export async function sendKhataReminder(entryId: string): Promise<ActionResult> {
  if (!isId(entryId)) return { ok: false, error: "invalid" }
  return run(() => apiPost(`/khata/${enc(entryId)}/reminders`, {}, () => mock.sendReminder(entryId)))
}

export async function sendReorderDraft(draftId: string): Promise<ActionResult> {
  if (!isId(draftId)) return { ok: false, error: "invalid" }
  return run(() => apiPost(`/reorder-drafts/${enc(draftId)}/send`, {}, mock.sendReorder))
}

export async function sendExpiryOffer(stockItemId: string): Promise<ActionResult> {
  if (!isId(stockItemId)) return { ok: false, error: "invalid" }
  return run(() =>
    apiPost(`/stock/${enc(stockItemId)}/expiry-offer`, {}, () => mock.sendExpiryOffer(stockItemId))
  )
}

export async function acknowledgeFakePayment(alertId: string): Promise<ActionResult> {
  if (!isId(alertId)) return { ok: false, error: "invalid" }
  return run(() =>
    apiPost(`/fake-payment-alerts/${enc(alertId)}/acknowledge`, {}, () => mock.acknowledgeFakePayment(alertId))
  )
}

export async function recordCashSales(_prev: ActionResult | null, formData: FormData): Promise<ActionResult> {
  const amount = Number(formData.get("amount"))
  if (!Number.isInteger(amount) || amount < 0 || amount > 1_00_00_000) return { ok: false, error: "invalid" }
  return run(() =>
    apiPost(`/merchants/${enc(MERCHANT_ID)}/cash-sales`, { amount }, () => mock.recordCashSales(amount))
  )
}

/** Records the hand-off only. The lender's own journey opens in a new tab; no money moves here. */
export async function handOffToLender(offerId: string): Promise<ActionResult> {
  if (!isId(offerId)) return { ok: false, error: "invalid" }
  return run(() => apiPost(`/offers/${enc(offerId)}/handoff`, {}, () => mock.recordHandoff(offerId)))
}

export async function turnOnEligibilityAlerts(): Promise<ActionResult> {
  return run(() =>
    apiPost(`/merchants/${enc(WHATSAPP_MERCHANT_ID)}/eligibility-alerts`, {}, mock.setRajuAlerts)
  )
}
