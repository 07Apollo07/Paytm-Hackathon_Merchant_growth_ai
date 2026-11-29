/**
 * Row types that mirror the canonical Postgres DDL in
 * `Postgres Schema — Non-Paytm Data.md` (local tables + backup_paytm_* tables).
 *
 * The API team owns the database; these types are the frontend's reading of that schema.
 * If the DDL changes, change this file to match. Never add a column here that the doc lacks
 * without flagging it (see "Schema gaps" at the bottom).
 *
 * Conventions:
 * - UUID / TIMESTAMPTZ / DATE arrive as ISO strings.
 * - NUMERIC(12,2) arrives as a string (Pydantic serialises Decimal as a string) or a number.
 *   Never do arithmetic on money in the frontend; format it with `formatINR()`.
 * - paytm_* columns are plain-text references, never foreign keys.
 */

export type UUID = string
export type ISODateTime = string
export type ISODate = string
/** NUMERIC(12,2). Display-only in the frontend. */
export type Numeric = string | number

// ---------------------------------------------------------------------------
// Phase 0: Foundation
// ---------------------------------------------------------------------------

export interface MerchantRow {
  id: UUID
  name: string
  phone: string | null
  /** External reference only (Paytm dashboard). */
  paytm_mid: string
  client_id: string | null
  /** Doc column; flagged for removal (no Paytm account, so no secret to store). Never sent to the browser. */
  staging_key?: never
  language: string
  demo_mode: boolean
  consent_status: string
  created_at: ISODateTime
}

export interface ShopRow {
  id: UUID
  merchant_id: UUID
  name: string
  address: string | null
  gstin: string | null
  created_at: ISODateTime
}

export interface CustomerRow {
  id: UUID
  shop_id: UUID
  name: string | null
  phone: string | null
  /** External reference only (validated via validate_vpa). */
  paytm_vpa: string | null
  created_at: ISODateTime
}

export type ConsentScope = "payments" | "khata" | "credit" | "seasonal"

export interface ConsentRecordRow {
  id: UUID
  merchant_id: UUID
  scope: ConsentScope
  granted_at: ISODateTime | null
  revoked_at: ISODateTime | null
  version: string | null
}

export type EventSource = "soundbox" | "webhook" | "whatsapp" | "system" | "mcp"

export interface EventRow {
  id: UUID
  shop_id: UUID
  source: EventSource
  type: string
  payload: Record<string, unknown> | null
  occurred_at: ISODateTime
  processed_at: ISODateTime | null
}

// ---------------------------------------------------------------------------
// Phase 1: Know the shop
// ---------------------------------------------------------------------------

export type PaymentMode = "paytm_upi" | "paytm_wallet" | "card" | "cash" | "other_upi"
export type BillStatus = "PENDING" | "PAID" | "FAILED"

export interface ExtractedBillItem {
  name: string
  qty: number | null
  unit_cost: Numeric | null
  /** OCR confidence below threshold: the merchant must check this line. */
  unclear?: boolean
}

export interface BillRow {
  id: UUID
  shop_id: UUID
  customer_id: UUID | null
  paytm_order_id: string | null
  paytm_txn_id: string | null
  amount: Numeric
  payment_mode: PaymentMode | null
  status: BillStatus
  bill_photo_url: string | null
  extracted_items: ExtractedBillItem[] | null
  price_rise_flag: boolean
  missed_scheme_flag: boolean
  reviewed_at: ISODateTime | null
  created_at: ISODateTime
}

export type KhataStatus = "owed" | "partially_paid" | "paid"

export interface KhataEntryRow {
  id: UUID
  shop_id: UUID
  customer_id: UUID | null
  customer_name: string
  customer_phone: string | null
  amount: Numeric
  status: KhataStatus
  due_date: ISODate | null
  reminder_sent_at: ISODateTime | null
  paytm_link_url: string | null
  whatsapp_sent_at: ISODateTime | null
  created_at: ISODateTime
}

export interface KhataPaymentRow {
  id: UUID
  khata_entry_id: UUID
  paytm_txn_id: string | null
  paytm_link_id: string | null
  amount: Numeric
  paid_at: ISODateTime
}

export interface DailyHisaabRow {
  id: UUID
  shop_id: UUID
  hisaab_date: ISODate
  sales_total: Numeric
  cash_total: Numeric
  upi_total: Numeric
  khata_collected: Numeric
  low_stock_count: number
  alert_summary: Record<string, unknown> | null
  created_at: ISODateTime
}

export interface FakePaymentAlertRow {
  id: UUID
  shop_id: UUID
  paytm_txn_id: string | null
  paytm_order_id: string | null
  amount: Numeric
  alert_time: ISODateTime
  acknowledged_at: ISODateTime | null
}

// ---------------------------------------------------------------------------
// Phase 2: Smarter stock
// ---------------------------------------------------------------------------

export interface StockItemRow {
  id: UUID
  shop_id: UUID
  sku: string | null
  name: string
  category: string | null
  batch_no: string | null
  expiry_date: ISODate | null
  qty_on_hand: number
  reorder_level: number
  unit_cost: Numeric | null
  selling_price: Numeric | null
  gs1_barcode: string | null
  gs1_datamatrix: string | null
  price_rise_flag: boolean
  missed_scheme_flag: boolean
  created_at: ISODateTime
  updated_at: ISODateTime
}

export interface StockMovementRow {
  id: UUID
  stock_item_id: UUID
  type: "IN" | "OUT" | "ADJUST"
  ref_type: "bill" | "sale" | "manual" | "reorder"
  ref_id: string | null
  qty: number
  cost_at_movement: Numeric | null
  created_at: ISODateTime
}

export type ReorderStatus = "pending" | "approved" | "sent" | "rejected"

export interface ReorderDraftRow {
  id: UUID
  shop_id: UUID
  stock_item_id: UUID
  distributor_vpa: string | null
  suggested_qty: number | null
  suggested_discount_pct: number | null
  status: ReorderStatus
  approved_by: string | null
  sent_at: ISODateTime | null
  created_at: ISODateTime
}

// ---------------------------------------------------------------------------
// Phase 3: See the money
// ---------------------------------------------------------------------------

export interface PnlSnapshotRow {
  id: UUID
  shop_id: UUID
  snapshot_date: ISODate
  /** Paytm sales only, unless the merchant entered cash sales. Label it so. */
  revenue_in: Numeric
  cogs_out: Numeric
  stock_value: Numeric
  margin_by_category: Record<string, unknown> | null
  forecast_next_7d: Record<string, unknown> | null
  created_at: ISODateTime
}

export interface CashFlowForecastRow {
  id: UUID
  shop_id: UUID
  forecast_date: ISODate
  expected_sales: Numeric
  known_bills: Numeric
  net_position: Numeric
  is_tight_day: boolean
  created_at: ISODateTime
}

// ---------------------------------------------------------------------------
// Phase 4: Credit
// ---------------------------------------------------------------------------

export interface CreditHealthRow {
  id: UUID
  shop_id: UUID
  score_band: "A" | "B" | "C" | "D" | null
  reasons: Record<string, unknown>[] | null
  updated_at: ISODateTime
}

export type LoanOfferStatus = "matching" | "not_matched" | "viewing" | "handed_off"

export interface LoanOfferRow {
  id: UUID
  shop_id: UUID
  lender: string
  amount: Numeric | null
  term_months: number | null
  apr: Numeric | null
  repayment_obligation: Numeric | null
  kfs_url: string | null
  status: LoanOfferStatus
  borrowing_check_flag: boolean
  created_at: ISODateTime
  /** Schema gap: not in the doc DDL yet (RBI field 6). */
  penal_charges?: string | null
  /** Schema gap: not in the doc DDL yet. Reason a lender didn't match. */
  not_matched_reason?: string | null
}

// ---------------------------------------------------------------------------
// Phase 6: Protect and support
// ---------------------------------------------------------------------------

export interface DeviceHealthRow {
  id: UUID
  shop_id: UUID
  device_type: "soundbox" | "edc"
  battery_level: number | null
  network_status: string | null
  announcement_status: string | null
  volume_level: number | null
  last_seen_at: ISODateTime | null
  ticket_id: string | null
  status: string | null
}

// ---------------------------------------------------------------------------
// Backup: Paytm equivalents (local mock of what Paytm MCP tools would return)
// ---------------------------------------------------------------------------

/** `mcp` = live Paytm; `local_mock` = synthetic fallback. The UI shows DemoChip on local_mock. */
export type PaytmSource = "mcp" | "local_mock"

export interface BackupPaytmOrderRow {
  id: UUID
  paytm_order_id: string
  paytm_mid: string | null
  paytm_txn_id: string | null
  amount: Numeric
  currency: string
  payment_mode: "UPI" | "Wallet" | "Card" | null
  status: "PENDING" | "SUCCESS" | "FAILED" | "CANCELLED"
  txn_token: string | null
  created_at: ISODateTime
  updated_at: ISODateTime
  source: PaytmSource
}

export interface BackupPaytmTransactionRow {
  id: UUID
  paytm_txn_id: string
  paytm_order_id: string | null
  paytm_mid: string | null
  amount: Numeric
  payment_mode: "UPI" | "Wallet" | "Card" | null
  status: "INITIATED" | "PROCESSING" | "SUCCESS" | "FAILED"
  txn_token: string | null
  response_json: Record<string, unknown> | null
  created_at: ISODateTime
  updated_at: ISODateTime
  source: PaytmSource
}

export interface BackupPaytmRefundRow {
  id: UUID
  paytm_ref_id: string
  paytm_order_id: string | null
  paytm_txn_id: string | null
  amount: Numeric
  preferred_destination: string | null
  status: "INITIATED" | "SUCCESS" | "FAILED" | "PENDING"
  failure_reason: string | null
  created_at: ISODateTime
  updated_at: ISODateTime
  source: PaytmSource
}

export interface BackupPaytmSettlementRow {
  id: UUID
  paytm_settlement_id: string
  settled_date: ISODate
  summary_type: "bill_list" | "transaction_list" | null
  total_amount: Numeric | null
  txn_count: number | null
  file_url: string | null
  created_at: ISODateTime
  source: PaytmSource
}

export interface BackupPaytmPaymentLinkRow {
  id: UUID
  paytm_link_id: string
  paytm_mid: string | null
  customer_name: string | null
  customer_email: string | null
  customer_phone: string | null
  amount: Numeric | null
  expiry_time: ISODateTime | null
  status: "ACTIVE" | "EXPIRED" | "COMPLETED" | "CANCELLED"
  created_at: ISODateTime
  updated_at: ISODateTime
  source: PaytmSource
}

export interface BackupPaytmLinkTransactionRow {
  id: UUID
  paytm_link_id: string
  paytm_order_id: string | null
  paytm_txn_id: string | null
  amount: Numeric | null
  status: "SUCCESS" | "FAILED" | "PENDING"
  created_at: ISODateTime
  source: PaytmSource
}

export interface BackupPaytmSubscriptionRow {
  id: UUID
  paytm_subscription_id: string
  paytm_mid: string | null
  customer_name: string | null
  amount: Numeric | null
  frequency: string | null
  status: "ACTIVE" | "PAUSED" | "CANCELLED" | "EXPIRED"
  next_due_date: ISODate | null
  created_at: ISODateTime
  updated_at: ISODateTime
  source: PaytmSource
}

export interface BackupPaytmQrCodeRow {
  id: UUID
  paytm_qr_id: string
  paytm_order_id: string | null
  amount: Numeric | null
  type: "STATIC" | "DYNAMIC" | null
  status: "ACTIVE" | "EXPIRED" | "SCANNED"
  qr_image_url: string | null
  created_at: ISODateTime
  source: PaytmSource
}

/*
 * Schema gaps the frontend needs (raised in CLAUDE.md "Known gaps"):
 * - loan_offers.penal_charges and a not-matched reason (RBI: all 7 fields, name unmatched lenders).
 * - customers opt-in flag for WhatsApp reminders (only message opted-in customers).
 * - distributors table (name, VPA) for reorder drafts.
 * - daily_hisaab UNIQUE (shop_id, hisaab_date).
 */
