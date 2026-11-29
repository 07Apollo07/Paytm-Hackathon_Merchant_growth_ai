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
import { apiPost, apiPostData, type PostOutcome } from "@/lib/api/client"
import type {
  BillPhotoResult,
  CartLineIn,
  CartView,
  CheckoutBody,
  CheckoutResult,
  PaymentMode,
  SaleBody,
  SaleResult,
} from "@/types/api"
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

// ---------------------------------------------------------------------------- checkout (barcode cart)

export type DataResult<T> = { ok: true; data: T } | { ok: false; error: "invalid" | "not_allowed" | "unavailable" }

const PAYMENT_MODES: readonly PaymentMode[] = ["paytm_upi", "cash", "card", "other_upi", "khata"]
const BARCODE_RE = /^[ -~]{1,64}$/
const CART_ID_RE = /^[\w-]{8,64}$/
const PHOTO_TYPES = ["image/jpeg", "image/png", "image/webp"] as const
const PHOTO_MAX_BYTES = 8 * 1024 * 1024

const validQty = (q: unknown) => Number.isInteger(q) && (q as number) >= 1 && (q as number) <= 500
const validCart = (lines: CartLineIn[]) =>
  Array.isArray(lines) && lines.length >= 1 && lines.length <= 100 &&
  lines.every((l) => typeof l.barcode === "string" && BARCODE_RE.test(l.barcode) && validQty(l.qty))

async function runData<T>(post: () => Promise<{ outcome: PostOutcome; data: T | null }>, refreshOn?: (d: T) => boolean):
  Promise<DataResult<T>> {
  try {
    const { outcome, data } = await post()
    if (outcome === "invalid") return { ok: false, error: "invalid" }
    if (outcome !== "ok" || data === null) return { ok: false, error: "not_allowed" }
    if (refreshOn?.(data)) refresh()
    return { ok: true, data }
  } catch (error) {
    console.error("[saakh] action failed", error)
    return { ok: false, error: "unavailable" }
  }
}

/** Price the scanned cart (read only). The client never adds up money itself. */
export async function priceCart(lines: CartLineIn[]): Promise<DataResult<CartView>> {
  if (!validCart(lines)) return { ok: false, error: "invalid" }
  const merchantId = await currentMerchantId()
  return runData(() => apiPostData<CartView>(`/merchants/${enc(merchantId)}/cart/price`, { lines }))
}

/** Checkout button: records the sale. Saakh records how the customer paid; it moves no money. */
export async function checkoutSale(input: SaleBody): Promise<DataResult<SaleResult>> {
  const { cartId, lines, paymentMode, customerId } = input
  if (!CART_ID_RE.test(cartId ?? "") || !PAYMENT_MODES.includes(paymentMode)) return { ok: false, error: "invalid" }
  if (!Array.isArray(lines) || lines.length < 1 || lines.length > 100) return { ok: false, error: "invalid" }
  if (!lines.every((l) => isId(l.stockItemId) && validQty(l.qty))) return { ok: false, error: "invalid" }
  if (customerId != null && !isId(customerId)) return { ok: false, error: "invalid" }
  if (paymentMode === "khata" && !customerId) return { ok: false, error: "invalid" }
  const merchantId = await currentMerchantId()
  return runData(
    () => apiPostData<SaleResult>(`/merchants/${enc(merchantId)}/sales`,
      { cartId, lines, paymentMode, customerId: customerId ?? null, source: "button" }),
    () => true,
  )
}

/** "Let Saakh check out": the checkout agent decides payment and customer; code records the sale. */
export async function agentCheckout(input: CheckoutBody): Promise<DataResult<CheckoutResult>> {
  const note = input.note?.trim() || null
  if (!CART_ID_RE.test(input.cartId ?? "") || !validCart(input.lines)) return { ok: false, error: "invalid" }
  if (note && note.length > 200) return { ok: false, error: "invalid" }
  const merchantId = await currentMerchantId()
  return runData(
    () => apiPostData<CheckoutResult>(`/ai/merchants/${enc(merchantId)}/checkout`,
      { cartId: input.cartId, lines: input.lines, note, language: input.language ?? null }),
    (d) => d.sale !== null,
  )
}

/** Stock-in photo: kind "products" (photo of the goods) or "receipt" (distributor bill). */
export async function stockInPhoto(formData: FormData): Promise<DataResult<BillPhotoResult>> {
  const kind = formData.get("kind")
  const photo = formData.get("photo")
  if ((kind !== "products" && kind !== "receipt") || !(photo instanceof File)) return { ok: false, error: "invalid" }
  if (!PHOTO_TYPES.includes(photo.type as (typeof PHOTO_TYPES)[number]) || photo.size > PHOTO_MAX_BYTES) {
    return { ok: false, error: "invalid" }
  }
  const imageBase64 = Buffer.from(await photo.arrayBuffer()).toString("base64")
  const merchantId = await currentMerchantId()
  const path = kind === "products" ? "stock-in/photo" : "purchase-bills/photo"
  return runData(() => apiPostData<BillPhotoResult>(`/ai/merchants/${enc(merchantId)}/${path}`,
    { imageBase64, mimeType: photo.type }))
}
