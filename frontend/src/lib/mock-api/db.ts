import "server-only"

/**
 * Offline fixture "database": rows shaped exactly like the canonical schema
 * (src/types/schema.ts). It plays the FastAPI backend when SAAKH_API_URL is unset or
 * unreachable, so the demo never breaks. Everything here is synthetic (source = local_mock).
 *
 * Demo story: Sunita Patil, Patil Kirana Stores, Kothrud, Pune, 18 days before Diwali
 * (Diwali 2026 = 8 Nov, so the demo "today" is 21 Oct 2026).
 *
 * State is module-level and mutable so the demo is interactive (confirm a bill → stock
 * rises). It resets when the server restarts. Delete this folder once the API is live.
 */
import type {
  BackupPaytmOrderRow,
  BillRow,
  ConsentRecordRow,
  CustomerRow,
  DeviceHealthRow,
  FakePaymentAlertRow,
  KhataEntryRow,
  KhataPaymentRow,
  LoanOfferRow,
  MerchantRow,
  ShopRow,
  StockItemRow,
} from "@/types/schema"

export const DEMO_TODAY = "2026-10-21"
const T = (time: string, day = DEMO_TODAY) => `${day}T${time}+05:30`

export const SUNITA_MERCHANT_ID = "6f1c2a30-0001-4000-8000-000000000001"
export const SUNITA_SHOP_ID = "6f1c2a30-0002-4000-8000-000000000001"
export const RAJU_MERCHANT_ID = "6f1c2a30-0001-4000-8000-000000000002"

const id = (group: number, n: number) =>
  `6f1c2a30-${String(group).padStart(4, "0")}-4000-8000-${String(n).padStart(12, "0")}`

function createDb() {
  const merchants: MerchantRow[] = [
    {
      id: SUNITA_MERCHANT_ID,
      name: "Sunita Patil",
      phone: null,
      paytm_mid: "DEMO-MID-PATIL01",
      client_id: null,
      language: "mr",
      demo_mode: true,
      consent_status: "granted",
      created_at: T("09:00:00", "2025-08-02"),
    },
    {
      id: RAJU_MERCHANT_ID,
      name: "Raju Sabziwala",
      phone: null,
      paytm_mid: "DEMO-MID-RAJU01",
      client_id: null,
      language: "hi",
      demo_mode: true,
      consent_status: "granted",
      created_at: T("09:00:00", "2026-07-18"),
    },
  ]

  const shops: ShopRow[] = [
    {
      id: SUNITA_SHOP_ID,
      merchant_id: SUNITA_MERCHANT_ID,
      name: "Patil Kirana Stores",
      address: "Karve Road, Kothrud, Pune 411038",
      gstin: null,
      created_at: T("09:00:00", "2025-08-02"),
    },
  ]

  const consent: ConsentRecordRow[] = (["payments", "khata", "credit", "seasonal"] as const).map((scope, i) => ({
    id: id(3, i + 1),
    merchant_id: SUNITA_MERCHANT_ID,
    scope,
    granted_at: T("10:00:00", "2025-08-02"),
    revoked_at: null,
    version: "2025-08",
  }))

  const customers: CustomerRow[] = ["Meena", "Arif", "Rahul", "Kavita", "Sameer"].map((name, i) => ({
    id: id(4, i + 1),
    shop_id: SUNITA_SHOP_ID,
    name,
    phone: null,
    paytm_vpa: null,
    created_at: T("10:00:00", "2025-09-01"),
  }))
  /** Schema gap: no opt-in column yet. Kept beside the rows until the API adds it. */
  const customerOptIn: Record<string, boolean> = {
    [id(4, 1)]: true,
    [id(4, 2)]: true,
    [id(4, 3)]: true,
    [id(4, 4)]: true,
    [id(4, 5)]: false,
  }

  const khataEntries: KhataEntryRow[] = [
    { n: 1, cust: 1, name: "Meena", amount: "1200.00", created: "2026-10-09" },
    { n: 2, cust: 2, name: "Arif", amount: "650.00", created: "2026-10-16" },
    { n: 3, cust: 3, name: "Rahul", amount: "450.00", created: DEMO_TODAY },
  ].map((e) => ({
    id: id(5, e.n),
    shop_id: SUNITA_SHOP_ID,
    customer_id: id(4, e.cust),
    customer_name: e.name,
    customer_phone: null,
    amount: e.amount,
    status: "owed",
    due_date: null,
    reminder_sent_at: null,
    paytm_link_url: `https://paytm.me/demo-${e.n}`,
    whatsapp_sent_at: e.n === 3 ? T("10:12:00") : null,
    created_at: T("10:00:00", e.created),
  }))

  const khataPayments: KhataPaymentRow[] = [
    { id: id(6, 1), khata_entry_id: id(5, 90), paytm_txn_id: "DEMO-TXN-K1", paytm_link_id: "DEMO-LINK-K1", amount: "1100.00", paid_at: T("18:20:00", "2026-10-06") },
    { id: id(6, 2), khata_entry_id: id(5, 91), paytm_txn_id: "DEMO-TXN-K2", paytm_link_id: "DEMO-LINK-K2", amount: "750.00", paid_at: T("12:05:00", "2026-10-14") },
  ]

  const stock = (
    n: number,
    name: string,
    category: string,
    qty: number,
    reorder: number,
    cost: string,
    expiry: string | null = null
  ): StockItemRow => ({
    id: id(7, n),
    shop_id: SUNITA_SHOP_ID,
    sku: `SKU-${n}`,
    name,
    category,
    batch_no: null,
    expiry_date: expiry,
    qty_on_hand: qty,
    reorder_level: reorder,
    unit_cost: cost,
    selling_price: null,
    gs1_barcode: null,
    gs1_datamatrix: null,
    price_rise_flag: n === 2,
    missed_scheme_flag: n === 4,
    created_at: T("10:00:00", "2025-09-01"),
    updated_at: T("10:00:00"),
  })

  const stockItems: StockItemRow[] = [
    stock(1, "Sweets box, 500 g", "Festive", 6, 20, "210.00"),
    stock(2, "Cooking oil, 1 L", "Staples", 14, 12, "168.00"),
    stock(3, "Toor dal, 1 kg", "Staples", 8, 10, "142.00"),
    stock(4, "Biscuits, family pack", "Snacks", 30, 24, "35.00"),
    stock(5, "Sugar, 5 kg", "Staples", 5, 6, "245.00"),
    stock(6, "Bread", "Dairy & bakery", 8, 6, "38.00", "2026-10-23"),
    stock(7, "Curd, 400 g", "Dairy & bakery", 12, 8, "32.00", "2026-10-23"),
    stock(8, "Basmati rice, 5 kg", "Staples", 9, 5, "520.00"),
    stock(9, "Tea, 250 g", "Beverages", 18, 10, "120.00"),
    stock(10, "Diya set", "Festive", 40, 30, "45.00"),
    stock(11, "Atta, 10 kg", "Staples", 7, 5, "395.00"),
  ]

  const bills: BillRow[] = [
    {
      id: id(8, 1),
      shop_id: SUNITA_SHOP_ID,
      customer_id: null,
      paytm_order_id: null,
      paytm_txn_id: null,
      amount: "11280.00",
      payment_mode: "other_upi",
      status: "PENDING",
      bill_photo_url: null,
      extracted_items: [
        { name: "Cooking oil, 1 L", qty: 12, unit_cost: "180.00" },
        { name: "Sweets box, 500 g", qty: 24, unit_cost: "210.00" },
        { name: "Toor dal, 1 kg", qty: 10, unit_cost: "142.00" },
        { name: "Biscuits, family pack", qty: 48, unit_cost: "35.00" },
        { name: "Sugar, 5 kg", qty: 4, unit_cost: "245.00", unclear: true },
      ],
      price_rise_flag: true,
      missed_scheme_flag: true,
      reviewed_at: null,
      created_at: T("09:10:00", "2026-10-20"),
    },
  ]
  /** Bill → distributor name, item → stock id. Schema gap: no distributors table yet. */
  const billMeta: Record<string, { distributor: string; billDate: string; itemStockIds: string[] }> = {
    [id(8, 1)]: {
      distributor: "Shree Traders",
      billDate: "2026-10-20",
      itemStockIds: [id(7, 2), id(7, 1), id(7, 3), id(7, 4), id(7, 5)],
    },
  }

  const fakePaymentAlerts: FakePaymentAlertRow[] = [
    {
      id: id(9, 1),
      shop_id: SUNITA_SHOP_ID,
      paytm_txn_id: null,
      paytm_order_id: "DEMO-ORD-2026102101142",
      amount: "340.00",
      alert_time: T("11:42:00"),
      acknowledged_at: null,
    },
  ]

  const loanOffers: LoanOfferRow[] = [
    {
      id: id(10, 1),
      shop_id: SUNITA_SHOP_ID,
      lender: "Sahyog Finance (demo)",
      amount: "35000.00",
      term_months: null,
      apr: "21.50",
      repayment_obligation: "215.00",
      kfs_url: "https://example.com/kfs/sahyog-demo.pdf",
      status: "matching",
      borrowing_check_flag: false,
      created_at: T("08:00:00"),
      penal_charges: "2% a month on the overdue amount",
    },
    {
      id: id(10, 2),
      shop_id: SUNITA_SHOP_ID,
      lender: "Kshitij Capital (demo)",
      amount: "25000.00",
      term_months: null,
      apr: "24.00",
      repayment_obligation: "232.00",
      kfs_url: "https://example.com/kfs/kshitij-demo.pdf",
      status: "matching",
      borrowing_check_flag: false,
      created_at: T("08:00:00"),
      penal_charges: "₹25 a day while overdue, capped at ₹500",
    },
    {
      id: id(10, 3),
      shop_id: SUNITA_SHOP_ID,
      lender: "Navodaya Credit (demo)",
      amount: null,
      term_months: null,
      apr: null,
      repayment_obligation: null,
      kfs_url: null,
      status: "not_matched",
      borrowing_check_flag: false,
      created_at: T("08:00:00"),
      not_matched_reason: "months_on_paytm:18:14",
    },
  ]
  /** Term in days for the daily-repayment offers (schema has term_months only: gap). */
  const offerTermDays: Record<string, number> = { [id(10, 1)]: 180, [id(10, 2)]: 120 }

  const devices: DeviceHealthRow[] = [
    {
      id: id(11, 1),
      shop_id: SUNITA_SHOP_ID,
      device_type: "soundbox",
      battery_level: 82,
      network_status: "good",
      announcement_status: "on",
      volume_level: 70,
      last_seen_at: T("11:44:00"),
      ticket_id: null,
      status: "working",
    },
  ]

  const paytmOrders: BackupPaytmOrderRow[] = [
    { amount: "120.00", time: "11:38:00", status: "SUCCESS" as const, n: 1141 },
    { amount: "85.00", time: "11:51:00", status: "SUCCESS" as const, n: 1143 },
    { amount: "460.00", time: "12:07:00", status: "SUCCESS" as const, n: 1144 },
  ].map((o) => ({
    id: id(12, o.n),
    paytm_order_id: `DEMO-ORD-20261021${String(o.n).padStart(5, "0")}`,
    paytm_mid: "DEMO-MID-PATIL01",
    paytm_txn_id: `DEMO-TXN-${o.n}`,
    amount: o.amount,
    currency: "INR",
    payment_mode: "UPI",
    status: o.status,
    txn_token: null,
    created_at: T(o.time),
    updated_at: T(o.time),
    source: "local_mock",
  }))

  return {
    merchants,
    shops,
    consent,
    customers,
    customerOptIn,
    khataEntries,
    khataPayments,
    stockItems,
    bills,
    billMeta,
    fakePaymentAlerts,
    loanOffers,
    offerTermDays,
    devices,
    paytmOrders,
    /** Ids of stock rows changed by the last confirmed bill (drives the row highlight). */
    changedStockIds: new Set<string>(),
    reorderSent: false,
    expiryOffersSent: new Set<string>(),
    cashSales: null as string | null,
    lastHeard: {
      transcript: "Rahul, ₹450 udhaar",
      customerName: "Rahul",
      amount: "450.00",
      confirmationSent: true,
    } as { transcript: string; customerName: string; amount: string; confirmationSent: boolean } | null,
    rajuAlertsOn: false,
  }
}

export type MockDb = ReturnType<typeof createDb>

// Survive dev-server hot reloads.
const globalForDb = globalThis as unknown as { __saakhMockDb?: MockDb }
export const db: MockDb = (globalForDb.__saakhMockDb ??= createDb())

export function resetDb() {
  globalForDb.__saakhMockDb = createDb()
  Object.assign(db, globalForDb.__saakhMockDb)
}

export const ids = { id }
