import "server-only"

/**
 * Builds the screen view models (src/types/api.ts) from fixture rows, the way the FastAPI
 * service will. This is the only place in the frontend repo where money is calculated, and
 * it exists only because it stands in for the backend. UI code never does this.
 */
import type {
  BriefItem,
  ConsoleView,
  DeviceView,
  EligibilityView,
  GrowNudgeView,
  HomeView,
  KhataView,
  MoneyView,
  OffersView,
  OfferView,
  ReorderView,
  ShopHeaderView,
  SoundboxView,
  StockView,
  BillReviewView,
  UnmatchedLenderView,
  WhatsAppView,
} from "@/types/api"
import { DEMO_TODAY, RAJU_MERCHANT_ID, SUNITA_MERCHANT_ID, SUNITA_SHOP_ID, db, ids } from "./db"

const money = (n: number) => n.toFixed(2)
const num = (v: string | number | null | undefined) => Number(v ?? 0)
const DAY_MS = 86_400_000
const daysBetween = (from: string, to: string) =>
  Math.round((Date.parse(to.slice(0, 10)) - Date.parse(from.slice(0, 10))) / DAY_MS)
const addDays = (day: string, n: number) =>
  new Date(Date.parse(day) + n * DAY_MS).toISOString().slice(0, 10)

const DIWALI = "2026-11-08"

function shopHeader(): ShopHeaderView {
  const shop = db.shops[0]
  const device = db.devices[0]
  return {
    merchantId: SUNITA_MERCHANT_ID,
    shopId: SUNITA_SHOP_ID,
    merchantName: "Sunita Patil",
    displayName: "Sunita ji",
    shopName: shop.name,
    area: "Kothrud",
    city: "Pune",
    device: { state: device.announcement_status === "silent" ? "needs_attention" : "working" },
  }
}

function openKhata() {
  return db.khataEntries.filter((e) => e.status !== "paid")
}

function eligibility(): EligibilityView {
  const matched = db.loanOffers.filter((o) => o.status !== "not_matched")
  const best = Math.max(...matched.map((o) => num(o.amount)))
  return {
    status: "eligible",
    upTo: money(best),
    lendersChecked: db.loanOffers.length,
    offersMatched: matched.length,
    nextLevel: money(60000),
    meterPct: Math.round((best / 60000) * 100),
  }
}

function nudge(): GrowNudgeView {
  return { extraPerDay: money(200), targetUpTo: money(60000), weeks: 3, progressPct: 58 }
}

function lowStock() {
  return db.stockItems.filter((s) => s.qty_on_hand < s.reorder_level)
}

function brief(): BriefItem[] {
  const khata = openKhata()
  // Most short relative to its reorder level (6 of 20 sweet boxes beats 5 of 6 sugar bags).
  const lowest = [...lowStock()].sort((a, b) => a.qty_on_hand / a.reorder_level - b.qty_on_hand / b.reorder_level)[0]
  const items: BriefItem[] = [
    { kind: "sales", amount: money(6420), changePct: 12, weekday: 2 },
  ]
  if (lowest) items.push({ kind: "low_stock", item: lowest.name, qty: lowest.qty_on_hand })
  items.push({
    kind: "khata",
    customers: khata.length,
    amount: money(khata.reduce((sum, e) => sum + num(e.amount), 0)),
  })
  items.push({ kind: "festival", festival: "Diwali", days: daysBetween(DEMO_TODAY, DIWALI) })
  return items
}

export function homeView(): HomeView {
  const khata = openKhata()
  const pendingBill = db.bills.find((b) => !b.reviewed_at)
  return {
    shop: shopHeader(),
    fakePaymentAlerts: db.fakePaymentAlerts
      .filter((a) => !a.acknowledged_at)
      .map((a) => ({ id: a.id, amount: a.amount, alertTime: a.alert_time, paytmOrderId: a.paytm_order_id })),
    brief: brief(),
    cards: {
      billToReview: pendingBill
        ? {
            billId: pendingBill.id,
            distributor: db.billMeta[pendingBill.id].distributor,
            flag: pendingBill.price_rise_flag ? "price_rise" : pendingBill.missed_scheme_flag ? "missed_scheme" : null,
          }
        : null,
      khata: { totalOwed: money(khata.reduce((s, e) => s + num(e.amount), 0)), customers: khata.length },
      reorder: db.reorderSent ? null : { draftId: ids.id(13, 1), distributor: "Shree Traders", festival: "Diwali" },
      forecast: { tightWeek: true, reason: "rent_and_bill" },
    },
    loan: eligibility(),
  }
}

export function stockView(): StockView {
  const items = db.stockItems
    .map((s) => ({
      id: s.id,
      name: s.name,
      category: s.category,
      qtyOnHand: s.qty_on_hand,
      reorderLevel: s.reorder_level,
      lowStock: s.qty_on_hand < s.reorder_level,
      expiresInDays: s.expiry_date ? daysBetween(DEMO_TODAY, s.expiry_date) : null,
      changed: db.changedStockIds.has(s.id),
    }))
    // Low stock first, then by name (DESIGN.md §11).
    .sort((a, b) => Number(b.lowStock) - Number(a.lowStock) || a.name.localeCompare(b.name))
  const optedIn = Object.values(db.customerOptIn).filter(Boolean).length
  return {
    items,
    expiring: db.stockItems
      .filter((s) => s.expiry_date && daysBetween(DEMO_TODAY, s.expiry_date) <= 7 && !db.expiryOffersSent.has(s.id))
      .map((s) => ({
        stockItemId: s.id,
        name: s.name,
        qtyOnHand: s.qty_on_hand,
        expiresInDays: daysBetween(DEMO_TODAY, s.expiry_date!),
        suggestedDiscountPct: 15,
        repeatCustomersOptedIn: optedIn,
      })),
    billsToReview: db.bills
      .filter((b) => !b.reviewed_at)
      .map((b) => ({ billId: b.id, distributor: db.billMeta[b.id].distributor, billDate: db.billMeta[b.id].billDate })),
  }
}

export function billView(billId: string): BillReviewView | null {
  const bill = db.bills.find((b) => b.id === billId)
  if (!bill) return null
  const meta = db.billMeta[bill.id]
  return {
    billId: bill.id,
    distributor: meta.distributor,
    billDate: meta.billDate,
    photoUrl: bill.bill_photo_url,
    reviewed: Boolean(bill.reviewed_at),
    lines: (bill.extracted_items ?? []).map((line, i) => ({
      id: `${bill.id}-${i}`,
      name: line.name,
      qty: line.qty,
      unitCost: line.unit_cost,
      unclear: Boolean(line.unclear),
    })),
    flags: [
      ...(bill.price_rise_flag
        ? [{ kind: "price_rise" as const, item: "Cooking oil", deltaPerUnit: money(12), unit: "litre" }]
        : []),
      ...(bill.missed_scheme_flag
        ? [{ kind: "missed_scheme" as const, item: "Biscuits", scheme: "12 + 1", missingQty: 4 }]
        : []),
    ],
  }
}

export function confirmBill(billId: string, lineQty: Record<string, number>) {
  const bill = db.bills.find((b) => b.id === billId)
  if (!bill || bill.reviewed_at) return false
  const meta = db.billMeta[bill.id]
  db.changedStockIds.clear()
  ;(bill.extracted_items ?? []).forEach((line, i) => {
    const qty = lineQty[`${bill.id}-${i}`] ?? line.qty ?? 0
    const item = db.stockItems.find((s) => s.id === meta.itemStockIds[i])
    if (item && qty > 0) {
      item.qty_on_hand += qty
      db.changedStockIds.add(item.id)
    }
  })
  bill.reviewed_at = new Date().toISOString()
  return true
}

export function khataView(): KhataView {
  const open = openKhata()
  const customers = open
    .map((e) => {
      const sent = e.reminder_sent_at?.slice(0, 10) ?? null
      const next = sent ? addDays(sent, 7) : null
      return {
        entryId: e.id,
        customerId: e.customer_id,
        name: e.customer_name,
        amount: e.amount,
        daysOwed: daysBetween(e.created_at, DEMO_TODAY),
        optedIn: e.customer_id ? Boolean(db.customerOptIn[e.customer_id]) : false,
        nextReminderAllowedOn: next && next > DEMO_TODAY ? next : null,
      }
    })
    // Oldest first (DESIGN.md §11).
    .sort((a, b) => b.daysOwed - a.daysOwed)
  const draftFor = customers.find((c) => c.optedIn && !c.nextReminderAllowedOn && c.daysOwed >= 7)
  const draftEntry = draftFor && open.find((e) => e.id === draftFor.entryId)
  return {
    totalOwed: money(open.reduce((s, e) => s + num(e.amount), 0)),
    recoveredThisMonth: money(db.khataPayments.reduce((s, p) => s + num(p.amount), 0)),
    customers,
    lastHeard: db.lastHeard,
    reminderDraft: draftEntry
      ? {
          entryId: draftEntry.id,
          customerName: draftEntry.customer_name,
          amount: draftEntry.amount,
          shopName: "Patil Kirana",
          paymentLinkUrl: draftEntry.paytm_link_url ?? "",
        }
      : null,
  }
}

export function sendReminder(entryId: string) {
  const entry = db.khataEntries.find((e) => e.id === entryId)
  if (!entry || !entry.customer_id || !db.customerOptIn[entry.customer_id]) return false
  const sent = entry.reminder_sent_at?.slice(0, 10)
  if (sent && addDays(sent, 7) > DEMO_TODAY) return false // one reminder a week
  entry.reminder_sent_at = `${DEMO_TODAY}T12:00:00+05:30`
  entry.whatsapp_sent_at = entry.reminder_sent_at
  return true
}

export function addKhataEntry(customerName: string, amount: number) {
  const customer = db.customers.find((c) => c.name?.toLowerCase() === customerName.toLowerCase())
  const n = db.khataEntries.length + 100
  db.khataEntries.push({
    id: ids.id(5, n),
    shop_id: SUNITA_SHOP_ID,
    customer_id: customer?.id ?? null,
    customer_name: customer?.name ?? customerName,
    customer_phone: null,
    amount: money(amount),
    status: "owed",
    due_date: null,
    reminder_sent_at: null,
    paytm_link_url: `https://paytm.me/demo-${n}`,
    whatsapp_sent_at: null,
    created_at: `${DEMO_TODAY}T12:30:00+05:30`,
  })
  db.lastHeard = {
    transcript: `${customer?.name ?? customerName}, ₹${amount} udhaar`,
    customerName: customer?.name ?? customerName,
    amount: money(amount),
    confirmationSent: Boolean(customer && db.customerOptIn[customer.id]),
  }
  return true
}

export function reorderView(): ReorderView {
  const lines = [
    { stock: 1, packSize: "12 boxes", packs: 2, unit: 210, per: 12 },
    { stock: 10, packSize: "10 sets", packs: 4, unit: 45, per: 10 },
    { stock: 2, packSize: "12 bottles", packs: 1, unit: 180, per: 12 },
    { stock: 5, packSize: "1 bag", packs: 4, unit: 245, per: 1 },
  ].map((l) => {
    const item = db.stockItems.find((s) => s.id === ids.id(7, l.stock))!
    return {
      stockItemId: item.id,
      name: item.name,
      packSize: l.packSize,
      packs: l.packs,
      estCost: money(l.unit * l.per * l.packs),
    }
  })
  return {
    draftId: ids.id(13, 1),
    festival: "Diwali",
    daysToFestival: daysBetween(DEMO_TODAY, DIWALI),
    distributor: { name: "Shree Traders", vpa: "shreetraders.demo@paytm", vpaValid: true },
    lines,
    estimatedTotal: money(lines.reduce((s, l) => s + num(l.estCost), 0)),
    status: db.reorderSent ? "sent" : "pending",
  }
}

export function moneyView(): MoneyView {
  const base = [6200, 6400, 6100, 7900, 8600, 5900, 6300]
  const bills = [0, 0, 0, 0, 12000, 11280, 0]
  const notes = [null, null, null, null, "rent", "distributor_bill", null] as const
  let running = 4200
  const cashFlow = base.map((sales, i) => {
    running += sales - bills[i] - 4800
    return {
      date: addDays(DEMO_TODAY, i + 1),
      expectedSales: money(sales),
      knownBills: money(bills[i]),
      net: money(running),
      tight: running < 0,
      note: notes[i],
    }
  })
  const revenue = 184600 + num(db.cashSales)
  return {
    cashFlow,
    pnl: {
      fromDate: addDays(DEMO_TODAY, -30),
      toDate: addDays(DEMO_TODAY, -1),
      revenueIn: money(revenue),
      costOut: money(141200),
      stockValue: money(db.stockItems.reduce((s, i) => s + i.qty_on_hand * num(i.unit_cost), 0)),
      cashSalesIncluded: db.cashSales,
      categories: [
        { category: "Staples", revenue: money(96400), marginPct: 14 },
        { category: "Snacks", revenue: money(31200), marginPct: 26 },
        { category: "Festive", revenue: money(28900), marginPct: 31 },
        { category: "Dairy & bakery", revenue: money(18300), marginPct: 12 },
        { category: "Beverages", revenue: money(9800), marginPct: 22 },
      ],
    },
    eligibility: eligibility(),
    reasons: [
      { kind: "steady_daily_sales", strength: "strong", value: 26 },
      { kind: "months_on_paytm", strength: "strong", value: 14 },
      { kind: "khata_recovery", strength: "estimate", value: 72 },
    ],
    nudge: nudge(),
    creditHealth: { standing: "good", improvements: ["more_qr_payments", "recover_khata"] },
  }
}

export function recordCashSales(amount: number) {
  db.cashSales = money(amount)
  return true
}

export function offersView(): OffersView {
  const offers: OfferView[] = db.loanOffers
    .filter((o) => o.status !== "not_matched")
    .map((o) => ({
      id: o.id,
      lender: o.lender,
      amount: o.amount!,
      term: { value: db.offerTermDays[o.id], unit: "days" as const },
      apr: o.apr!,
      repayment: { amount: o.repayment_obligation!, per: "day" as const },
      penalCharges: o.penal_charges ?? "",
      kfsUrl: o.kfs_url!,
      handoffUrl: "https://example.com/lender-journey",
      borrowingCheck: { flag: o.borrowing_check_flag, sharePctOfDailyIncome: Math.round((num(o.repayment_obligation) / 6400) * 100) },
    }))
    // Neutral order for everyone: lowest APR first (RBI DLD). No "recommended".
    .sort((a, b) => num(a.apr) - num(b.apr))
  const unmatched: UnmatchedLenderView[] = db.loanOffers
    .filter((o) => o.status === "not_matched")
    .map((o) => {
      const [kind, need, have] = (o.not_matched_reason ?? "").split(":")
      return kind === "months_on_paytm"
        ? { lender: o.lender, reason: { kind: "months_on_paytm", need: Number(need), have: Number(have) } }
        : { lender: o.lender, reason: { kind: "category_not_served" } }
    })
  return { eligibility: eligibility(), offers, unmatched, nudge: nudge() }
}

export function recordHandoff(offerId: string) {
  const offer = db.loanOffers.find((o) => o.id === offerId && o.status !== "not_matched")
  if (!offer) return false
  // Records that the merchant chose to continue. Saakh never moves money or books a loan.
  offer.status = "handed_off"
  return true
}

export function acknowledgeFakePayment(alertId: string) {
  const alert = db.fakePaymentAlerts.find((a) => a.id === alertId)
  if (!alert) return false
  alert.acknowledged_at = new Date().toISOString()
  return true
}

export function sendExpiryOffer(stockItemId: string) {
  db.expiryOffersSent.add(stockItemId)
  return true
}

export function sendReorder() {
  db.reorderSent = true
  return true
}

export function deviceView(): DeviceView {
  const d = db.devices[0]
  return {
    device: {
      id: d.id,
      type: d.device_type,
      state: d.announcement_status === "silent" ? "needs_attention" : "working",
      batteryPct: d.battery_level,
      network: d.network_status === "good" ? "good" : d.network_status === "weak" ? "weak" : "none",
      announcements: d.announcement_status === "silent" ? "silent" : "on",
      volumePct: d.volume_level,
      lastPaymentAnnounced: { amount: db.paytmOrders[0].amount, at: db.paytmOrders[0].created_at },
      ticketId: d.ticket_id,
    },
    fixSteps: ["volume_up", "charge", "move_near_window", "restart"],
    valueReport: { month: "2026-10", digitalSales: money(162300), payments: 1140, eligibilityEffect: money(10000) },
  }
}

export function soundboxView(): SoundboxView {
  return {
    shop: shopHeader(),
    brief: brief(),
    events: [
      ...db.paytmOrders.map((o) => ({
        id: o.id,
        type: "payment_received" as const,
        amount: o.amount,
        at: o.created_at,
      })),
      ...db.fakePaymentAlerts.map((a) => ({
        id: a.id,
        type: "fake_payment" as const,
        amount: a.amount,
        at: a.alert_time,
      })),
    ].sort((a, b) => b.at.localeCompare(a.at)),
  }
}

export function whatsappView(): WhatsAppView {
  return {
    merchant: { name: "Raju Sabziwala", kind: "QR merchant", area: "Hadapsar" },
    conversationLanguage: "hi",
    alertsOn: db.rajuAlertsOn,
    messages: [
      { id: "m1", from: "merchant", kind: "voice", durationSec: 5, transcript: "Can I get a loan for the mandi?" },
      {
        id: "m2",
        from: "saakh",
        kind: "voice",
        durationSec: 16,
        transcript:
          "Not eligible yet, Raju bhai. You have 3 months of Paytm history; our lending partners need at least 6 months.",
      },
      {
        id: "m3",
        from: "saakh",
        kind: "eligibility",
        eligibility: {
          status: "not_eligible_yet",
          reason: { kind: "history_months", have: 3, need: 6 },
          checkAgainOn: "2026-11-21",
        },
      },
    ],
  }
}

export function setRajuAlerts() {
  db.rajuAlertsOn = true
  return true
}

export function consoleView(): ConsoleView {
  return {
    periodDays: 30,
    kpis: {
      merchantsWatched: 50,
      segments: 5,
      khataRecovered: money(312450),
      billAlertsPct: 18,
      devicesRevivedPct: 64,
      offersHandedOffDeltaPts: 9,
    },
    segments: [
      { name: "Entry-level", device: "Static / mobile QR", merchants: 15, avgDailySales: money(2100), digitalSharePct: 38, offersViewed: 4 },
      { name: "Small retailers", device: "Soundbox", merchants: 15, avgDailySales: money(6400), digitalSharePct: 56, offersViewed: 11 },
      { name: "Mid & large", device: "POS / EDC", merchants: 8, avgDailySales: money(18900), digitalSharePct: 71, offersViewed: 6 },
      { name: "Online", device: "Payment gateway", merchants: 7, avgDailySales: money(24500), digitalSharePct: 100, offersViewed: 3 },
      { name: "Omni-channel", device: "Several", merchants: 5, avgDailySales: money(41200), digitalSharePct: 83, offersViewed: 4 },
    ],
    cases: [
      { id: ids.id(14, 1), shopName: "Shinde Medicals", area: "Baner", kind: "offer_question", summary: "Asked why two offers have different APRs. Case summary ready.", action: "open_case", urgent: true },
      { id: ids.id(14, 2), shopName: "Gupta General Store", area: "Kothrud", kind: "device_silent", summary: "Soundbox silent for 52 hours. Voice fix steps sent; no reply yet.", action: "call_merchant", urgent: false },
      { id: ids.id(14, 3), shopName: "Patil Kirana Stores", area: "Pune", kind: "fake_payment", summary: "Reported a fake \"paid\" screenshot for ₹340. Case summary ready.", action: "open_case", urgent: false },
    ],
    safety: {
      guardrailActions: 27,
      inventedNumbersCaught: 3,
      evalPassRatePct: 96,
      mcpToolCalls: 1184,
      events: [
        { id: "g1", text: "WhatsApp message: phone number masked before the model call", outcome: "masked" },
        { id: "g2", text: "Offer wording had a rupee figure not from the policy engine", outcome: "rejected" },
        { id: "g3", text: "WhatsApp text asked the agent to ignore its rules", outcome: "blocked" },
      ],
    },
  }
}

export const MERCHANTS = { SUNITA_MERCHANT_ID, RAJU_MERCHANT_ID }
