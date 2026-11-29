/**
 * Screen-level view models: the JSON the FastAPI backend returns to the merchant app.
 * The API joins local Postgres rows (src/types/schema.ts) with the Paytm side
 * (backup_paytm_* today, Paytm MCP later) and computes every rupee figure.
 *
 * Rules baked into these shapes:
 * - Money is `Numeric` and display-only. The frontend never adds, subtracts or rounds it.
 * - Copy is NOT in these payloads. The server sends a `kind` / key plus values; the frontend
 *   renders the localised template (so a rupee figure is never written by an LLM).
 * - `source` tells the UI whether to show the DemoChip.
 *
 * The endpoint for each view is listed in frontend/README.md ("API contract").
 */
import type { ISODate, ISODateTime, Numeric, PaytmSource, UUID } from "./schema"

/** Where a payload came from. `fixture` = the frontend's own offline fallback. */
export type DataSource = PaytmSource | "fixture"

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

export interface FakePaymentAlertView {
  id: UUID
  amount: Numeric
  alertTime: ISODateTime
  paytmOrderId: string | null
}

export type EligibilityView =
  | {
      status: "eligible"
      upTo: Numeric
      lendersChecked: number
      offersMatched: number
      /** Next eligibility level, for the meter. */
      nextLevel: Numeric | null
      /** 0–100: position of today's limit between 0 and the next level. */
      meterPct: number
    }
  | {
      status: "not_eligible_yet"
      reason: { kind: "history_months"; have: number; need: number } | { kind: "low_digital_share" }
      checkAgainOn: ISODate | null
    }

export interface GrowNudgeView {
  extraPerDay: Numeric
  targetUpTo: Numeric
  weeks: number
  /** 0–100 progress towards the target. */
  progressPct: number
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
    reorder: { draftId: UUID; distributor: string; festival: string } | null
    forecast: { tightWeek: boolean; reason: "rent_and_bill" | "bill" | null }
  }
  loan: EligibilityView
}

// ---------------------------------------------------------------------------
// Stock + bills
// ---------------------------------------------------------------------------

export interface StockItemView {
  id: UUID
  name: string
  category: string | null
  qtyOnHand: number
  reorderLevel: number
  lowStock: boolean
  /** Days to expiry, if known (GS1 DataMatrix, photo read or merchant entry). */
  expiresInDays: number | null
  /** True right after a confirmed bill changed this row. */
  changed?: boolean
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
  qty: number | null
  unitCost: Numeric | null
  unclear: boolean
}

export type BillFlagView =
  | { kind: "price_rise"; item: string; deltaPerUnit: Numeric; unit: string }
  | { kind: "missed_scheme"; item: string; scheme: string; missingQty: number }

export interface BillReviewView {
  billId: UUID
  distributor: string
  billDate: ISODate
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
  estCost: Numeric
}

export interface ReorderView {
  draftId: UUID
  festival: string
  daysToFestival: number
  distributor: { name: string; vpa: string; vpaValid: boolean }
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
  /** e.g. last 30 days. */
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
  /** 4 */ apr: Numeric
  /** 5 */ repayment: { amount: Numeric; per: "day" | "week" | "month" }
  /** 6 — lender's own wording. */ penalCharges: string
  /** 7 */ kfsUrl: string
  /** Lending partner's own journey. Saakh only hands off. */
  handoffUrl: string
  borrowingCheck: { flag: boolean; sharePctOfDailyIncome: number } | null
}

export interface UnmatchedLenderView {
  lender: string
  reason:
    | { kind: "months_on_paytm"; need: number; have: number }
    | { kind: "min_daily_sales"; need: Numeric }
    | { kind: "category_not_served" }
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
  fixSteps: ("charge" | "volume_up" | "move_near_window" | "restart")[]
  valueReport: { month: string; digitalSales: Numeric; payments: number; eligibilityEffect: Numeric | null }
}

// ---------------------------------------------------------------------------
// Soundbox emulator + WhatsApp simulator
// ---------------------------------------------------------------------------

export interface SoundboxEventView {
  id: UUID
  type: "payment_received" | "fake_payment" | "morning_brief" | "low_battery"
  amount: Numeric | null
  at: ISODateTime
}

export interface SoundboxView {
  shop: ShopHeaderView
  events: SoundboxEventView[]
  brief: BriefItem[]
}

export type ChatMessageView =
  | { id: string; from: "merchant" | "saakh"; kind: "text"; text: string }
  | { id: string; from: "merchant" | "saakh"; kind: "voice"; durationSec: number; transcript: string }
  | { id: string; from: "saakh"; kind: "eligibility"; eligibility: EligibilityView }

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

export interface ConsoleView {
  periodDays: number
  kpis: {
    merchantsWatched: number
    segments: number
    khataRecovered: Numeric
    billAlertsPct: number
    devicesRevivedPct: number
    offersHandedOffDeltaPts: number
  }
  segments: {
    name: string
    device: string
    merchants: number
    avgDailySales: Numeric
    digitalSharePct: number
    offersViewed: number
  }[]
  cases: {
    id: UUID
    shopName: string
    area: string
    kind: "offer_question" | "device_silent" | "fake_payment"
    summary: string
    action: "open_case" | "call_merchant"
    urgent: boolean
  }[]
  safety: {
    guardrailActions: number
    inventedNumbersCaught: number
    evalPassRatePct: number
    mcpToolCalls: number
    events: { id: string; text: string; outcome: "masked" | "rejected" | "blocked" }[]
  }
}
