/**
 * Saakh API contract. Mirrors API/app/saakh/models.py — the backend owns it.
 * When the backend changes, update this file to match (OpenAPI: <SAAKH_API_URL minus /api>/docs).
 *
 * - Money is a rupee string ("450.00"), display-only: never add, subtract or round it here.
 * - No user-facing sentences come from the server except chat transcripts: it sends kinds and
 *   values, the frontend renders localized templates.
 * - Every response is wrapped as { data, source }.
 */
import type { ISODate, ISODateTime, Numeric, UUID } from "./schema"

export type DataSource = "mcp" | "local_mock"

export interface Envelope<T> {
  data: T
  source: DataSource
}

// ---------------------------------------------------------------------------
// Shared
// ---------------------------------------------------------------------------

export type DeviceState = "working" | "needs_attention" | "offline"

export interface ShopHeaderView {
  merchantId: UUID
  shopId: UUID
  merchantName: string
  /** How Saakh addresses the merchant, e.g. "Sunita ji". */
  displayName: string
  shopName: string
  area: string
  city: string
  device: { state: DeviceState }
}

export interface MerchantSummary {
  merchantId: UUID
  /** Demo alias usable in place of merchantId ("sunita", "raju"). */
  alias: string | null
  merchantName: string
  shopName: string
  segment: "entry_level" | "small" | "mid_large" | "online" | "omni"
  deviceType: "qr" | "soundbox" | "edc" | "gateway" | "multi"
  area: string
  language: string
}

export interface FakePaymentAlertView {
  id: UUID
  amount: Numeric
  claimedAt: ISODateTime
  alertTime: ISODateTime
  paytmOrderId: string | null
}

export type EligibilityView =
  | {
      status: "eligible"
      upTo: Numeric
      lendersChecked: number
      offersMatched: number
      nextLevel: Numeric | null
      /** 0–100: today's limit as a share of the next level. */
      meterPct: number
    }
  | {
      status: "not_eligible_yet"
      reason: { kind: "history_months"; have: number; need: number } | { kind: "low_daily_sales"; need: Numeric }
      checkAgainOn: ISODate | null
    }

export interface GrowNudgeView {
  extraPerDay: Numeric
  targetUpTo: Numeric
  weeks: number
  /** 0–100 progress towards the target. */
  progressPct: number
  estimate: boolean
}

// ---------------------------------------------------------------------------
// Home
// ---------------------------------------------------------------------------

export type BriefItem =
  | { kind: "sales"; amount: Numeric; changePct: number; weekday: number }
  | { kind: "low_stock"; item: string; qty: number }
  | { kind: "khata"; customers: number; amount: Numeric }
  | { kind: "festival"; festival: string; days: number }
  | { kind: "expiry"; items: string[]; days: number; discountPct: number }
  | { kind: "tight_week" }

export interface HomeView {
  shop: ShopHeaderView
  fakePaymentAlerts: FakePaymentAlertView[]
  brief: BriefItem[]
  cards: {
    billToReview: { billId: UUID; distributor: string; flag: "price_rise" | "missed_scheme" | null } | null
    khata: { totalOwed: Numeric; customers: number }
    reorder: { draftId: UUID; distributor: string; festival: string | null } | null
    forecast: { tightWeek: boolean; reason: "rent_and_bill" | "rent" | "bill" | null }
  }
  loan: EligibilityView
}

// ---------------------------------------------------------------------------
// Stock + purchase bills
// ---------------------------------------------------------------------------

export interface StockItemView {
  id: UUID
  name: string
  category: string | null
  unit: string
  qtyOnHand: number
  reorderLevel: number
  lowStock: boolean
  /** Units on distributor bills awaiting review. */
  arrivingQty: number
  /** Days to expiry, if known. */
  expiresInDays: number | null
  /** Changed by the bill confirmed in the last 15 minutes. */
  changed: boolean
  /** Barcode printed on the item (demo: synthetic, per shop). */
  barcode: string | null
}

export interface ExpiringItemView {
  stockItemId: UUID
  name: string
  qtyOnHand: number
  expiresInDays: number
  suggestedDiscountPct: number
  repeatCustomersOptedIn: number
}

export interface StockView {
  items: StockItemView[]
  expiring: ExpiringItemView[]
  billsToReview: { billId: UUID; distributor: string; billDate: ISODate }[]
}

export interface BillLineView {
  id: string
  name: string
  qty: number
  freeQty: number
  unitCost: Numeric
  lineTotal: Numeric
  unclear: boolean
  unclearReason: string | null
}

export type BillFlagView =
  | { kind: "price_rise"; item: string; deltaPerUnit: Numeric; previousUnitCost: Numeric; unit: string }
  | { kind: "missed_scheme"; item: string; scheme: string; missingQty: number }

export interface BillReviewView {
  billId: UUID
  distributor: string
  billNo: string | null
  billDate: ISODate
  total: Numeric
  photoUrl: string | null
  lines: BillLineView[]
  flags: BillFlagView[]
  reviewed: boolean
}

// ---------------------------------------------------------------------------
// Khata
// ---------------------------------------------------------------------------

export interface KhataCustomerView {
  entryId: UUID
  customerId: UUID | null
  name: string
  amount: Numeric
  daysOwed: number
  optedIn: boolean
  /** Null when a reminder can be sent now; otherwise the date the weekly limit lifts. */
  nextReminderAllowedOn: ISODate | null
}

export interface KhataView {
  totalOwed: Numeric
  recoveredThisMonth: Numeric
  customers: KhataCustomerView[]
  lastHeard: { transcript: string; customerName: string; amount: Numeric; confirmationSent: boolean } | null
  reminderDraft: {
    entryId: UUID
    customerName: string
    amount: Numeric
    shopName: string
    paymentLinkUrl: string
  } | null
}

// ---------------------------------------------------------------------------
// Reorder
// ---------------------------------------------------------------------------

export interface ReorderLineView {
  stockItemId: UUID
  name: string
  packSize: string
  packs: number
  units: number
  estCost: Numeric
}

export interface ReorderView {
  draftId: UUID
  festival: string | null
  daysToFestival: number | null
  distributor: { name: string; vpa: string | null; vpaValid: boolean }
  lines: ReorderLineView[]
  estimatedTotal: Numeric
  status: "pending" | "sent"
}

// ---------------------------------------------------------------------------
// Money
// ---------------------------------------------------------------------------

export interface CashFlowDayView {
  date: ISODate
  expectedSales: Numeric
  knownBills: Numeric
  net: Numeric
  tight: boolean
  note: "rent" | "distributor_bill" | null
}

export interface PnlView {
  fromDate: ISODate
  toDate: ISODate
  revenueIn: Numeric
  costOut: Numeric
  stockValue: Numeric
  cashSalesIncluded: Numeric | null
  categories: { category: string; revenue: Numeric; marginPct: number }[]
}

export interface LimitReasonView {
  kind: "steady_daily_sales" | "months_on_paytm" | "khata_recovery" | "digital_share" | "bill_regularity"
  strength: "strong" | "estimate"
  value: number
}

export interface CreditHealthView {
  standing: "good" | "fair" | "building"
  improvements: ("pay_bills_on_time" | "more_qr_payments" | "recover_khata" | "keep_soundbox_on")[]
}

export interface MoneyView {
  cashFlow: CashFlowDayView[]
  pnl: PnlView
  eligibility: EligibilityView
  reasons: LimitReasonView[]
  nudge: GrowNudgeView | null
  creditHealth: CreditHealthView
}

// ---------------------------------------------------------------------------
// Offers (RBI Digital Lending Directions: neutral, all 7 fields, lowest APR first)
// ---------------------------------------------------------------------------

export interface OfferView {
  id: UUID
  /** 1 */ lender: string
  /** 2 */ amount: Numeric
  /** 3 */ term: { value: number; unit: "days" | "months" }
  /** 4 — percent, e.g. "24.00" */ apr: string
  /** 5 */ repayment: { amount: Numeric; per: "day" | "week" | "month" }
  /** 6 — lender's own wording. */ penalCharges: string
  /** 7 */ kfsUrl: string
  /** Lending partner's own journey. Saakh only hands off. */
  handoffUrl: string
  status: "matching" | "viewing" | "handed_off"
  borrowingCheck: { flag: boolean; sharePctOfDailyIncome: number }
}

export interface UnmatchedLenderView {
  lender: string
  reason: { kind: "months_on_paytm"; need: number; have: number } | { kind: "min_daily_sales"; need: Numeric }
}

export interface OffersView {
  eligibility: EligibilityView
  /** Already sorted by the server: lowest APR first. Never re-sort or highlight. */
  offers: OfferView[]
  unmatched: UnmatchedLenderView[]
  nudge: GrowNudgeView | null
}

// ---------------------------------------------------------------------------
// Device + value report
// ---------------------------------------------------------------------------

export interface DeviceView {
  device: {
    id: UUID
    type: "soundbox" | "edc"
    state: DeviceState
    batteryPct: number | null
    network: "good" | "weak" | "none"
    announcements: "on" | "silent"
    volumePct: number | null
    lastPaymentAnnounced: { amount: Numeric; at: ISODateTime } | null
    ticketId: string | null
  }
  /** Empty when the device is fine. */
  fixSteps: ("charge" | "volume_up" | "move_near_window" | "restart")[]
  valueReport: {
    month: string
    digitalSales: Numeric
    payments: number
    deviceFee: Numeric | null
    eligibilityEffect: Numeric | null
  }
}

// ---------------------------------------------------------------------------
// Soundbox emulator + WhatsApp simulator
// ---------------------------------------------------------------------------

export interface SoundboxEventView {
  id: UUID
  type: "payment_received" | "fake_payment" | "low_battery"
  amount: Numeric | null
  at: ISODateTime
}

export interface SoundboxView {
  shop: ShopHeaderView
  events: SoundboxEventView[]
  brief: BriefItem[]
}

export type ChatMessageView =
  | { id: string; sender: "merchant" | "saakh"; kind: "text"; text: string }
  | { id: string; sender: "merchant" | "saakh"; kind: "voice"; durationSec: number; transcript: string }
  | { id: string; sender: "saakh"; kind: "eligibility"; eligibility: EligibilityView }

export interface WhatsAppView {
  merchant: { name: string; kind: string; area: string }
  conversationLanguage: string
  /** Merchant asked to be told when offers open up. */
  alertsOn: boolean
  messages: ChatMessageView[]
}

// ---------------------------------------------------------------------------
// Ops console (Paytm's side)
// ---------------------------------------------------------------------------

export type ConsoleCaseView =
  | { id: UUID; shopName: string; area: string; kind: "offer_question"; detail: { question: string | null };
      action: "open_case" | "call_merchant"; urgent: boolean }
  | { id: UUID; shopName: string; area: string; kind: "device_silent";
      detail: { hours: number; deviceType: string; ticketId: string | null };
      action: "open_case" | "call_merchant"; urgent: boolean }
  | { id: UUID; shopName: string; area: string; kind: "fake_payment"; detail: { amount: Numeric; at: ISODateTime };
      action: "open_case" | "call_merchant"; urgent: boolean }

export interface ConsoleView {
  periodDays: number
  kpis: {
    merchantsWatched: number
    segments: number
    khataRecovered: Numeric
    billAlertsPct: number
    devicesSilent: number
    devicesRevivedPct: number
    offersHandedOff: number
  }
  segments: {
    segment: string
    name: string
    device: string
    merchants: number
    avgDailySales: Numeric
    /** Null where Saakh has no cash data for the segment. */
    digitalSharePct: number | null
    offersViewed: number
  }[]
  cases: ConsoleCaseView[]
  safety: {
    guardrailActions: number
    inventedNumbersCaught: number
    /** Null until evals have run. */
    evalPassRatePct: number | null
    mcpToolCalls: number
    events: { id: string; text: string; outcome: "masked" | "rejected" | "blocked" }[]
  }
}

// ---------------------------------------------------------------------------
// Checkout (barcode cart)
// ---------------------------------------------------------------------------

export type PaymentMode = "paytm_upi" | "cash" | "card" | "other_upi" | "khata"
export type CartWarning = "unknown_barcode" | "stock_below_zero" | "low_stock_after_sale"
export type SaleWarning = "stock_below_zero" | "low_stock_after_sale"
export type CheckoutWarning = CartWarning | "customer_not_found" | "payment_unclear"

export interface CartLineIn {
  barcode: string
  qty: number
}

export interface PricedLine {
  barcode: string
  /** Null = this barcode isn't in the shop's stock. */
  stockItemId: UUID | null
  name: string | null
  unit: string | null
  qty: number
  unitPrice: Numeric | null
  lineTotal: Numeric | null
  qtyOnHand: number | null
  warning: CartWarning | null
}

export interface CartView {
  /** Duplicate barcodes merged, in first-scanned order. */
  lines: PricedLine[]
  /** Known lines only. */
  total: Numeric
  unknownBarcodes: string[]
}

export interface SaleBody {
  /** One id per cart; a repeat answers 409. */
  cartId: string
  lines: { stockItemId: UUID; qty: number }[]
  paymentMode: PaymentMode
  customerId?: UUID | null
  source?: "button" | "agent"
}

export interface SaleResult {
  billId: UUID
  total: Numeric
  items: { stockItemId: UUID; name: string; qtyOnHand: number; lowStock: boolean }[]
  warnings: SaleWarning[]
}

export interface CustomerSummary {
  id: UUID
  name: string
  optedIn: boolean
}

// ---------------------------------------------------------------------------
// AI agents (/api/ai)
// ---------------------------------------------------------------------------

export type AgentSource = "ai" | "template"
export type FallbackReason = "ai_off" | "timeout" | "error" | "guardrail" | "unparsed"

export interface AgentReply {
  agent: string
  /** Model-written and guardrail-checked. Null = render your own template. */
  text: string | null
  language: string
  source: AgentSource
  fallbackReason: FallbackReason | null
}

export interface CheckoutBody {
  cartId: string
  lines: CartLineIn[]
  note?: string | null
  language?: string | null
}

export interface CheckoutResult {
  plan: {
    paymentMode: PaymentMode | null
    customerId: UUID | null
    customerName: string | null
    warnings: CheckoutWarning[]
  } | null
  /** Null = nothing was recorded: finish with the Checkout button. */
  sale: SaleResult | null
  reply: AgentReply
}

export interface BillPhotoResult {
  /** Open /bills/{billId}: nothing touches stock until confirmed. */
  billId: UUID
  lines: number
  unclearLines: number
  source: AgentSource
  fallbackReason: FallbackReason | null
}
