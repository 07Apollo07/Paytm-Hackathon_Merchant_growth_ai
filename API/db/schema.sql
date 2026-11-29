-- Paytm Saakh — canonical schema (SQLite)
--
-- Source of truth for the database. Derived from the DDL in
-- "Postgres Schema — Non-Paytm Data.md", converted to SQLite and corrected.
-- See API/db/README.md for every change from that doc and why.
--
-- Conventions
--   ids         TEXT (uuid4 string)
--   money       INTEGER paise, column suffix _paise  (₹450.00 -> 45000). Never REAL.
--   timestamps  TEXT ISO-8601 with offset, e.g. 2026-10-21T11:42:00+05:30
--   dates       TEXT YYYY-MM-DD
--   booleans    INTEGER 0/1
--   json        TEXT containing JSON (query with json_extract)
--   paytm_*     plain-text references to Paytm records. NEVER foreign keys.
--
-- Every connection must run:  PRAGMA foreign_keys = ON;  PRAGMA journal_mode = WAL;

-- ============================================================
-- Phase 0: Foundation
-- ============================================================

CREATE TABLE merchants (
  id             TEXT PRIMARY KEY,
  name           TEXT NOT NULL,                       -- person, e.g. Sunita Patil
  phone          TEXT,
  paytm_mid      TEXT NOT NULL,                       -- external reference only
  paytm_since    TEXT NOT NULL,                       -- date first took Paytm payments
  segment        TEXT NOT NULL CHECK (segment IN ('entry_level','small','mid_large','online','omni')),
  language       TEXT NOT NULL DEFAULT 'en' CHECK (language IN ('mr','hi','en','kn','ta')),
  demo_mode      INTEGER NOT NULL DEFAULT 1 CHECK (demo_mode IN (0,1)),
  consent_status TEXT NOT NULL DEFAULT 'pending' CHECK (consent_status IN ('pending','granted','revoked')),
  created_at     TEXT NOT NULL
);

CREATE TABLE shops (
  id           TEXT PRIMARY KEY,
  merchant_id  TEXT NOT NULL REFERENCES merchants(id),
  name         TEXT NOT NULL,
  category     TEXT NOT NULL,                         -- kirana, vegetables, medical, general_store, ...
  device_type  TEXT NOT NULL CHECK (device_type IN ('qr','soundbox','edc','gateway','multi')),
  address      TEXT,
  area         TEXT,                                  -- Kothrud, Hadapsar, ...
  city         TEXT,
  pincode      TEXT,
  lat          REAL,
  lng          REAL,
  gstin        TEXT,
  created_at   TEXT NOT NULL
);

CREATE TABLE customers (
  id              TEXT PRIMARY KEY,
  shop_id         TEXT NOT NULL REFERENCES shops(id),
  name            TEXT NOT NULL,
  phone           TEXT,
  paytm_vpa       TEXT,                               -- external reference only
  payer_hash      TEXT,                               -- sha256 of VPA/phone; used by win-back & loyalty
  whatsapp_opt_in INTEGER NOT NULL DEFAULT 0 CHECK (whatsapp_opt_in IN (0,1)),
  created_at      TEXT NOT NULL
);

CREATE TABLE consent_records (
  id          TEXT PRIMARY KEY,
  merchant_id TEXT NOT NULL REFERENCES merchants(id),
  scope       TEXT NOT NULL CHECK (scope IN ('payments','khata','credit','seasonal','location')),
  granted_at  TEXT,
  revoked_at  TEXT,
  version     TEXT NOT NULL
);

CREATE TABLE events (
  id           TEXT PRIMARY KEY,
  shop_id      TEXT REFERENCES shops(id),
  source       TEXT NOT NULL CHECK (source IN ('soundbox','webhook','whatsapp','system','mcp','app')),
  type         TEXT NOT NULL,                         -- payment_received, payment_claimed, device_silent, ...
  payload      TEXT,                                  -- JSON
  occurred_at  TEXT NOT NULL,
  processed_at TEXT
);

-- ============================================================
-- Phase 1: Know the shop
-- ============================================================

CREATE TABLE distributors (
  id          TEXT PRIMARY KEY,
  shop_id     TEXT NOT NULL REFERENCES shops(id),
  name        TEXT NOT NULL,                          -- Shree Traders
  phone       TEXT,
  paytm_vpa   TEXT,                                   -- validated via validate_vpa; external ref
  credit_days INTEGER NOT NULL DEFAULT 0,
  visit_days  TEXT,                                   -- JSON list of weekdays, 0=Mon
  created_at  TEXT NOT NULL
);

CREATE TABLE stock_items (
  id                  TEXT PRIMARY KEY,
  shop_id             TEXT NOT NULL REFERENCES shops(id),
  distributor_id      TEXT REFERENCES distributors(id),
  sku                 TEXT NOT NULL,
  name                TEXT NOT NULL,
  category            TEXT NOT NULL,
  unit                TEXT NOT NULL,                  -- pack, bottle, kg, litre, pc
  pack_size           INTEGER NOT NULL DEFAULT 1,     -- units per distributor case
  batch_no            TEXT,
  expiry_date         TEXT,                           -- latest batch; GS1 / photo-read / merchant entry
  shelf_life_days     INTEGER,
  qty_on_hand         INTEGER NOT NULL DEFAULT 0,     -- must equal SUM of stock_movements
  reorder_level       INTEGER NOT NULL DEFAULT 0,
  unit_cost_paise     INTEGER,                        -- last purchase rate
  selling_price_paise INTEGER,                        -- GST-inclusive shelf price
  mrp_paise           INTEGER,
  gst_rate_pct        INTEGER,
  gs1_barcode         TEXT,                           -- EAN-13 (no expiry encoded)
  gs1_datamatrix      TEXT,                           -- GS1 DataMatrix / 128 (batch + expiry)
  price_rise_flag     INTEGER NOT NULL DEFAULT 0 CHECK (price_rise_flag IN (0,1)),
  missed_scheme_flag  INTEGER NOT NULL DEFAULT 0 CHECK (missed_scheme_flag IN (0,1)),
  created_at          TEXT NOT NULL,
  updated_at          TEXT NOT NULL,
  UNIQUE (shop_id, sku)
);

-- Distributor bills (stock-in). Created from a bill photo; nothing touches stock until confirmed.
CREATE TABLE purchase_bills (
  id                 TEXT PRIMARY KEY,
  shop_id            TEXT NOT NULL REFERENCES shops(id),
  distributor_id     TEXT REFERENCES distributors(id),
  bill_no            TEXT,
  bill_date          TEXT NOT NULL,
  total_paise        INTEGER NOT NULL,
  due_date           TEXT,
  payment_status     TEXT NOT NULL DEFAULT 'unpaid' CHECK (payment_status IN ('unpaid','paid')),
  paid_at            TEXT,
  status             TEXT NOT NULL DEFAULT 'pending_review' CHECK (status IN ('pending_review','confirmed','rejected')),
  bill_photo_url     TEXT,
  extracted_items    TEXT,                            -- JSON: raw OCR/vision output
  price_rise_flag    INTEGER NOT NULL DEFAULT 0 CHECK (price_rise_flag IN (0,1)),
  missed_scheme_flag INTEGER NOT NULL DEFAULT 0 CHECK (missed_scheme_flag IN (0,1)),
  reviewed_at        TEXT,
  created_at         TEXT NOT NULL
);

CREATE TABLE purchase_bill_items (
  id               TEXT PRIMARY KEY,
  purchase_bill_id TEXT NOT NULL REFERENCES purchase_bills(id),
  stock_item_id    TEXT REFERENCES stock_items(id),   -- NULL until matched
  raw_name         TEXT NOT NULL,                     -- as printed on the bill
  qty              INTEGER NOT NULL,
  free_qty         INTEGER NOT NULL DEFAULT 0,
  rate_paise       INTEGER NOT NULL,
  line_total_paise INTEGER NOT NULL,
  scheme_text      TEXT,                              -- e.g. "12+1"
  unclear          INTEGER NOT NULL DEFAULT 0 CHECK (unclear IN (0,1)),
  unclear_reason   TEXT
);

-- Customer sales (money in). Linked to Paytm only when paid through Paytm.
CREATE TABLE bills (
  id             TEXT PRIMARY KEY,
  shop_id        TEXT NOT NULL REFERENCES shops(id),
  customer_id    TEXT REFERENCES customers(id),       -- NULL for walk-ins
  paytm_order_id TEXT,                                -- external reference only
  paytm_txn_id   TEXT,                                -- external reference only
  amount_paise   INTEGER NOT NULL,
  payment_mode   TEXT NOT NULL CHECK (payment_mode IN ('paytm_upi','paytm_wallet','card','cash','other_upi','khata')),
  status         TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','PAID','FAILED','CREDIT')),
  created_at     TEXT NOT NULL
);

CREATE TABLE bill_items (
  id               TEXT PRIMARY KEY,
  bill_id          TEXT NOT NULL REFERENCES bills(id),
  stock_item_id    TEXT NOT NULL REFERENCES stock_items(id),
  qty              INTEGER NOT NULL,
  rate_paise       INTEGER NOT NULL,
  line_total_paise INTEGER NOT NULL
);

CREATE TABLE khata_entries (
  id               TEXT PRIMARY KEY,
  shop_id          TEXT NOT NULL REFERENCES shops(id),
  customer_id      TEXT REFERENCES customers(id),
  bill_id          TEXT REFERENCES bills(id),
  customer_name    TEXT NOT NULL,
  customer_phone   TEXT,
  amount_paise     INTEGER NOT NULL,
  status           TEXT NOT NULL DEFAULT 'owed' CHECK (status IN ('owed','partially_paid','paid')),
  source           TEXT NOT NULL DEFAULT 'tap' CHECK (source IN ('voice','tap','sale')),
  due_date         TEXT,
  reminder_sent_at TEXT,
  paytm_link_url   TEXT,                              -- from create_payment_link
  whatsapp_sent_at TEXT,                              -- confirmation to the customer
  created_at       TEXT NOT NULL
);

CREATE TABLE khata_payments (
  id             TEXT PRIMARY KEY,
  khata_entry_id TEXT NOT NULL REFERENCES khata_entries(id),
  mode           TEXT NOT NULL CHECK (mode IN ('paytm_link','paytm_upi','cash','other_upi')),
  paytm_txn_id   TEXT,                                -- external reference only
  paytm_link_id  TEXT,                                -- external reference only
  amount_paise   INTEGER NOT NULL,
  paid_at        TEXT NOT NULL
);

CREATE TABLE stock_movements (
  id               TEXT PRIMARY KEY,
  stock_item_id    TEXT NOT NULL REFERENCES stock_items(id),
  type             TEXT NOT NULL CHECK (type IN ('IN','OUT','ADJUST','EXPIRED')),
  ref_type         TEXT NOT NULL CHECK (ref_type IN ('purchase_bill','sale','manual','reorder','opening')),
  ref_id           TEXT,
  qty              INTEGER NOT NULL,                  -- signed: IN > 0, OUT/EXPIRED < 0, ADJUST either
  cost_at_movement_paise INTEGER,
  created_at       TEXT NOT NULL
);

-- Shop running costs Paytm never sees (rent, electricity). Feeds the cash-flow forecast.
CREATE TABLE expenses (
  id           TEXT PRIMARY KEY,
  shop_id      TEXT NOT NULL REFERENCES shops(id),
  kind         TEXT NOT NULL CHECK (kind IN ('rent','electricity','salary','other')),
  amount_paise INTEGER NOT NULL,
  due_date     TEXT NOT NULL,
  paid_at      TEXT,
  created_at   TEXT NOT NULL
);

CREATE TABLE daily_hisaab (
  id                    TEXT PRIMARY KEY,
  shop_id               TEXT NOT NULL REFERENCES shops(id),
  hisaab_date           TEXT NOT NULL,
  sales_total_paise     INTEGER NOT NULL DEFAULT 0,
  cash_total_paise      INTEGER NOT NULL DEFAULT 0,
  upi_total_paise       INTEGER NOT NULL DEFAULT 0,
  khata_collected_paise INTEGER NOT NULL DEFAULT 0,
  low_stock_count       INTEGER NOT NULL DEFAULT 0,
  alert_summary         TEXT,                          -- JSON
  created_at            TEXT NOT NULL,
  UNIQUE (shop_id, hisaab_date)
);

CREATE TABLE fake_payment_alerts (
  id              TEXT PRIMARY KEY,
  shop_id         TEXT NOT NULL REFERENCES shops(id),
  event_id        TEXT REFERENCES events(id),          -- the payment_claimed event
  paytm_txn_id    TEXT,                                -- external reference only
  paytm_order_id  TEXT,                                -- external reference only
  amount_paise    INTEGER NOT NULL,
  claimed_at      TEXT NOT NULL,
  alert_time      TEXT NOT NULL,
  acknowledged_at TEXT
);

-- ============================================================
-- Phase 2: Smarter stock
-- ============================================================

CREATE TABLE reorder_drafts (
  id                     TEXT PRIMARY KEY,
  batch_id               TEXT NOT NULL,                -- one draft order = all rows sharing a batch_id
  festival               TEXT,                         -- e.g. Diwali, for festival drafts
  shop_id                TEXT NOT NULL REFERENCES shops(id),
  stock_item_id          TEXT NOT NULL REFERENCES stock_items(id),
  distributor_id         TEXT REFERENCES distributors(id),
  distributor_vpa        TEXT,                         -- validated via validate_vpa
  reason                 TEXT CHECK (reason IN ('low_stock','festival','expiry','seasonal')),
  suggested_qty          INTEGER,
  suggested_discount_pct INTEGER,                      -- expiry items
  status                 TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','sent','rejected')),
  approved_by            TEXT,
  sent_at                TEXT,
  created_at             TEXT NOT NULL
);

-- ============================================================
-- Phase 3: See the money
-- ============================================================

CREATE TABLE pnl_snapshots (
  id                 TEXT PRIMARY KEY,
  shop_id            TEXT NOT NULL REFERENCES shops(id),
  snapshot_date      TEXT NOT NULL,
  revenue_in_paise   INTEGER NOT NULL DEFAULT 0,       -- labelled "from your Paytm sales and bills"
  cogs_out_paise     INTEGER NOT NULL DEFAULT 0,
  stock_value_paise  INTEGER NOT NULL DEFAULT 0,
  margin_by_category TEXT,                             -- JSON
  forecast_next_7d   TEXT,                             -- JSON
  created_at         TEXT NOT NULL,
  UNIQUE (shop_id, snapshot_date)
);

-- Cash sales the merchant adds by hand (Paytm can't see cash). The latest entry for a period is used.
CREATE TABLE cash_sales_entries (
  id           TEXT PRIMARY KEY,
  shop_id      TEXT NOT NULL REFERENCES shops(id),
  amount_paise INTEGER NOT NULL,
  period_from  TEXT NOT NULL,
  period_to    TEXT NOT NULL,
  created_at   TEXT NOT NULL
);

CREATE TABLE cash_flow_forecasts (
  id                   TEXT PRIMARY KEY,
  shop_id              TEXT NOT NULL REFERENCES shops(id),
  forecast_date        TEXT NOT NULL,
  expected_sales_paise INTEGER NOT NULL DEFAULT 0,
  known_bills_paise    INTEGER NOT NULL DEFAULT 0,
  known_bills_detail   TEXT,                           -- JSON: [{kind, label, amount_paise}]
  net_position_paise   INTEGER NOT NULL DEFAULT 0,
  is_tight_day         INTEGER NOT NULL DEFAULT 0 CHECK (is_tight_day IN (0,1)),
  created_at           TEXT NOT NULL,
  UNIQUE (shop_id, forecast_date)
);

-- ============================================================
-- Phase 4: Credit
-- ============================================================

-- Mock lending partners and their stated rules (the demo's "mock lender API").
CREATE TABLE lenders (
  id            TEXT PRIMARY KEY,
  name          TEXT NOT NULL,
  criteria      TEXT NOT NULL,                         -- JSON: min_paytm_months, tiers [{min_avg_daily_paise, max_amount_paise}]
  apr_pct       REAL NOT NULL,
  term_days     INTEGER NOT NULL,
  penal_charges TEXT NOT NULL,
  kfs_url       TEXT NOT NULL,
  created_at    TEXT NOT NULL
);

CREATE TABLE credit_health (
  id                    TEXT PRIMARY KEY,
  shop_id               TEXT NOT NULL UNIQUE REFERENCES shops(id),
  score_band            TEXT CHECK (score_band IN ('A','B','C','D')),
  eligible_amount_paise INTEGER,                        -- 0 = not eligible yet
  paytm_months          INTEGER,
  reasons               TEXT,                           -- JSON
  nudge                 TEXT,                           -- JSON: {next_amount_paise, extra_daily_paise, weeks}
  updated_at            TEXT NOT NULL
);

-- One row per lender per check: matched offers AND lenders that didn't match (RBI: name them).
CREATE TABLE loan_offers (
  id                         TEXT PRIMARY KEY,
  shop_id                    TEXT NOT NULL REFERENCES shops(id),
  lender_id                  TEXT NOT NULL REFERENCES lenders(id),
  amount_paise               INTEGER,
  term_days                  INTEGER,
  apr_pct                    REAL,
  repayment_obligation_paise INTEGER,                  -- per day
  penal_charges              TEXT,
  kfs_url                    TEXT,
  status                     TEXT NOT NULL DEFAULT 'matching' CHECK (status IN ('matching','not_matched','viewing','handed_off')),
  not_matched_reason         TEXT,
  borrowing_check_flag       INTEGER NOT NULL DEFAULT 0 CHECK (borrowing_check_flag IN (0,1)),
  created_at                 TEXT NOT NULL
);

-- ============================================================
-- Phase 6: Protect and support
-- ============================================================

CREATE TABLE device_health (
  id                  TEXT PRIMARY KEY,
  shop_id             TEXT NOT NULL REFERENCES shops(id),
  device_id           TEXT NOT NULL,
  device_type         TEXT NOT NULL CHECK (device_type IN ('qr','soundbox','edc')),
  battery_level       INTEGER,
  network_status      TEXT,                            -- good, weak, offline
  announcement_status TEXT,                            -- on, muted, failing
  volume_level        INTEGER,
  monthly_fee_paise   INTEGER,                         -- for the value report
  last_seen_at        TEXT,
  ticket_id           TEXT,
  status              TEXT NOT NULL CHECK (status IN ('ok','attention','silent'))
);

-- ============================================================
-- Paytm mirror (local fallback; we have no Paytm account, so this IS the Paytm side)
-- ============================================================

CREATE TABLE backup_paytm_orders (
  id             TEXT PRIMARY KEY,
  paytm_order_id TEXT NOT NULL UNIQUE,
  paytm_mid      TEXT NOT NULL,
  paytm_txn_id   TEXT,
  cust_id        TEXT,
  amount_paise   INTEGER NOT NULL,
  currency       TEXT NOT NULL DEFAULT 'INR',
  payment_mode   TEXT,                                 -- UPI, WALLET, CARD
  status         TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','SUCCESS','FAILED','CANCELLED')),
  txn_token      TEXT,
  created_at     TEXT NOT NULL,
  updated_at     TEXT NOT NULL,
  source         TEXT NOT NULL DEFAULT 'local_mock' CHECK (source IN ('mcp','local_mock'))
);

CREATE TABLE backup_paytm_transactions (
  id             TEXT PRIMARY KEY,
  paytm_txn_id   TEXT NOT NULL UNIQUE,
  paytm_order_id TEXT NOT NULL,
  paytm_mid      TEXT NOT NULL,
  amount_paise   INTEGER NOT NULL,
  payment_mode   TEXT,
  payer_hash     TEXT,                                 -- hashed payer VPA; never the raw VPA
  status         TEXT NOT NULL DEFAULT 'INITIATED' CHECK (status IN ('INITIATED','PROCESSING','SUCCESS','FAILED')),
  txn_token      TEXT,
  response_json  TEXT,
  created_at     TEXT NOT NULL,
  updated_at     TEXT NOT NULL,
  source         TEXT NOT NULL DEFAULT 'local_mock' CHECK (source IN ('mcp','local_mock'))
);

CREATE TABLE backup_paytm_refunds (
  id                    TEXT PRIMARY KEY,
  paytm_ref_id          TEXT NOT NULL UNIQUE,
  paytm_order_id        TEXT,
  paytm_txn_id          TEXT,
  amount_paise          INTEGER NOT NULL,
  preferred_destination TEXT,
  status                TEXT NOT NULL DEFAULT 'INITIATED' CHECK (status IN ('INITIATED','SUCCESS','FAILED','PENDING')),
  failure_reason        TEXT,
  created_at            TEXT NOT NULL,
  updated_at            TEXT NOT NULL,
  source                TEXT NOT NULL DEFAULT 'local_mock' CHECK (source IN ('mcp','local_mock'))
);

CREATE TABLE backup_paytm_settlements (
  id                  TEXT PRIMARY KEY,
  paytm_settlement_id TEXT NOT NULL UNIQUE,
  paytm_mid           TEXT NOT NULL,
  settled_date        TEXT NOT NULL,
  summary_type        TEXT,                            -- bill_list, transaction_list
  total_amount_paise  INTEGER NOT NULL,
  txn_count           INTEGER NOT NULL,
  file_url            TEXT,
  created_at          TEXT NOT NULL,
  source              TEXT NOT NULL DEFAULT 'local_mock' CHECK (source IN ('mcp','local_mock'))
);

CREATE TABLE backup_paytm_payment_links (
  id             TEXT PRIMARY KEY,
  paytm_link_id  TEXT NOT NULL UNIQUE,
  paytm_mid      TEXT NOT NULL,
  link_url       TEXT NOT NULL,
  link_type      TEXT NOT NULL DEFAULT 'FIXED',      -- FIXED, GENERIC
  link_name      TEXT,
  link_description TEXT,
  customer_name  TEXT,
  customer_email TEXT,
  customer_phone TEXT,
  amount_paise   INTEGER NOT NULL,
  expiry_time    TEXT,
  status         TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','EXPIRED','COMPLETED','CANCELLED')),
  created_at     TEXT NOT NULL,
  updated_at     TEXT NOT NULL,
  source         TEXT NOT NULL DEFAULT 'local_mock' CHECK (source IN ('mcp','local_mock'))
);

CREATE TABLE backup_paytm_link_transactions (
  id             TEXT PRIMARY KEY,
  paytm_link_id  TEXT NOT NULL,
  paytm_order_id TEXT,
  paytm_txn_id   TEXT,
  amount_paise   INTEGER NOT NULL,
  status         TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('SUCCESS','FAILED','PENDING')),
  created_at     TEXT NOT NULL,
  source         TEXT NOT NULL DEFAULT 'local_mock' CHECK (source IN ('mcp','local_mock'))
);

CREATE TABLE backup_paytm_subscriptions (
  id                    TEXT PRIMARY KEY,
  paytm_subscription_id TEXT NOT NULL UNIQUE,
  paytm_mid             TEXT NOT NULL,
  cust_id               TEXT,
  customer_name         TEXT,
  amount_paise          INTEGER NOT NULL,
  max_amount_paise      INTEGER,
  frequency             TEXT,                          -- e.g. "1 MONTH"
  start_date            TEXT,
  expiry_date           TEXT,
  status                TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','PAUSED','CANCELLED','EXPIRED')),
  next_due_date         TEXT,
  created_at            TEXT NOT NULL,
  updated_at            TEXT NOT NULL,
  source                TEXT NOT NULL DEFAULT 'local_mock' CHECK (source IN ('mcp','local_mock'))
);

CREATE TABLE backup_paytm_qr_codes (
  id             TEXT PRIMARY KEY,
  paytm_qr_id    TEXT NOT NULL UNIQUE,
  paytm_mid      TEXT NOT NULL,
  paytm_order_id TEXT,
  amount_paise   INTEGER,                              -- NULL for static QR
  type           TEXT NOT NULL CHECK (type IN ('STATIC','DYNAMIC')),
  status         TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','EXPIRED','SCANNED')),
  qr_data        TEXT,                                 -- upi://pay?... string encoded in the QR
  qr_image_url   TEXT,
  created_at     TEXT NOT NULL,
  source         TEXT NOT NULL DEFAULT 'local_mock' CHECK (source IN ('mcp','local_mock'))
);

-- ============================================================
-- Indexes
-- ============================================================

CREATE INDEX idx_shops_merchant           ON shops(merchant_id);
CREATE INDEX idx_customers_shop           ON customers(shop_id);
CREATE INDEX idx_events_shop_occurred     ON events(shop_id, occurred_at);
CREATE INDEX idx_stock_items_shop         ON stock_items(shop_id);
CREATE INDEX idx_stock_movements_item     ON stock_movements(stock_item_id, created_at);
CREATE INDEX idx_stock_movements_ref      ON stock_movements(ref_id);
CREATE INDEX idx_purchase_bills_shop      ON purchase_bills(shop_id, bill_date);
CREATE INDEX idx_purchase_bill_items_bill ON purchase_bill_items(purchase_bill_id);
CREATE INDEX idx_bills_shop_date          ON bills(shop_id, created_at);
CREATE INDEX idx_bills_paytm_order        ON bills(paytm_order_id);
CREATE INDEX idx_bills_paytm_txn          ON bills(paytm_txn_id);
CREATE INDEX idx_bill_items_bill          ON bill_items(bill_id);
CREATE INDEX idx_bill_items_stock         ON bill_items(stock_item_id);
CREATE INDEX idx_khata_entries_shop       ON khata_entries(shop_id, status);
CREATE INDEX idx_khata_payments_entry     ON khata_payments(khata_entry_id);
CREATE INDEX idx_khata_payments_link      ON khata_payments(paytm_link_id);
CREATE INDEX idx_expenses_shop_due        ON expenses(shop_id, due_date);
CREATE INDEX idx_reorder_drafts_shop      ON reorder_drafts(shop_id, status);
CREATE INDEX idx_loan_offers_shop         ON loan_offers(shop_id, status);
CREATE INDEX idx_device_health_shop       ON device_health(shop_id);
CREATE INDEX idx_fake_alerts_shop         ON fake_payment_alerts(shop_id);
CREATE INDEX idx_bp_orders_mid            ON backup_paytm_orders(paytm_mid, created_at);
CREATE INDEX idx_bp_txn_order             ON backup_paytm_transactions(paytm_order_id);
CREATE INDEX idx_bp_txn_mid               ON backup_paytm_transactions(paytm_mid, created_at);
CREATE INDEX idx_bp_refund_order          ON backup_paytm_refunds(paytm_order_id);
CREATE INDEX idx_bp_settlement_mid_date   ON backup_paytm_settlements(paytm_mid, settled_date);
CREATE INDEX idx_bp_link_status           ON backup_paytm_payment_links(status);
CREATE INDEX idx_bp_link_txn_link         ON backup_paytm_link_transactions(paytm_link_id);
CREATE INDEX idx_bp_qr_mid                ON backup_paytm_qr_codes(paytm_mid);
