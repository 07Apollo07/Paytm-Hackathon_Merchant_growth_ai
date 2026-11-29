# Postgres Schema — Non-Paytm Data

> **Superseded for implementation (2026-11-29):** the database is SQLite for now, and the canonical DDL is `API/db/schema.sql`. `API/db/README.md` lists every change from the DDL below. The ownership model in this doc (Paytm data by reference only, never FKs) still holds.

## Core logic

| Layer | Where it lives | Who owns it |
|-------|---------------|-------------|
| Paytm transactions, refunds, settlements, payment links, subscriptions, QR codes | **Paytm / MCP** — fetched live by the agent via MCP tools | Paytm |
| Merchant profile, shops, inventory, khata, bills, local cash, reorder drafts, P&L forecasts, credit health, device health, events, consent | **Postgres (Aiven)** — your app's source of truth for anything Paytm does not see | You |

**Rule:** Postgres never stores a full copy of a Paytm transaction. It stores a *reference* (`paytm_order_id`, `paytm_txn_id`, `paytm_link_id`, etc.) as plain text so your API can join a local record to the external Paytm record at query time. The agent/MCP resolves the Paytm side; your API serves the Postgres side.

---

## Entity map — Postgres ↔ Paytm (external)

```
Postgres (local, yours)                    Paytm (external, via MCP)
---------------                            -----------------------
merchants ─────┬─ paytm_mid                merchants (Paytm dashboard)
               │
shops ─────────┴─ shop_id                  (no Paytm equivalent)
               │
customers ─────┼─ paytm_vpa (validated)    Paytm customer / VPA
               │
bills ─────────┼─ paytm_order_id           Paytm order / transaction
               │     paytm_txn_id
               │
khata_entries ──────────────────────────── (purely local ledger)
               │
khata_payments ┼─ paytm_txn_id             Paytm transaction used to settle khata
               │     paytm_link_id         Paytm payment link sent via WhatsApp
               │
stock_items ───┴────────────────────────── (purely local inventory)
               │
stock_movements ── ref_to bill / /sale / manual / reorder  (local)
               │
daily_hisaab ───────────────────────────── (computed local aggregate)
               │
reorder_drafts ┼─ distributor_vpa          Paytm-validated VPA (validate_vpa)
               │
pnl_snapshots ┌─ derived from bills + stock + mirrored Paytm settlement summary
cash_flow_forecasts ──────────────────────── (computed local model)
credit_health ┌─ derived from Paytm order history (via MCP) + local cash flow
loan_offers ─────────────────────────────── (local matching engine)
device_health ┼─ Soundbox/EDC events       (local, no Paytm equivalent)
events ───────┴──────────────────────────── (local event bus)
consent_records ─────────────────────────── (local GDPR-style consent)
```

---

## Tables required for the app (Postgres)

### merchants
Local merchant identity. `paytm_mid` is the only link to Paytm — it is **not** a foreign key because the Paytm merchant record lives outside Postgres.

| Column | Type | Notes |
|--------|------|-------|
| id | UUID PK | |
| name | TEXT | Sunita, Raju |
| phone | TEXT | |
| paytm_mid | TEXT | Paytm Merchant ID (staging) — external reference only |
| client_id | TEXT | Paytm API client id |
| staging_key | TEXT | Paytm checksum key |
| language | TEXT | Default 'en' |
| demo_mode | BOOLEAN | Default true |
| consent_status | TEXT | Links to consent_records |
| created_at | TIMESTAMPTZ | |

### shops
Physical storefronts belonging to a merchant. No Paytm equivalent.

| Column | Type | Notes |
|--------|------|-------|
| id | UUID PK | |
| merchant_id | UUID FK → merchants | |
| name | TEXT | |
| address | TEXT | |
| gstin | TEXT | |
| created_at | TIMESTAMPTZ | |

### customers
Local customers of the shop. Paytm has its own customer records (not mirrored here).

| Column | Type | Notes |
|--------|------|-------|
| id | UUID PK | |
| shop_id | UUID FK → shops | |
| name | TEXT | |
| phone | TEXT | |
| paytm_vpa | TEXT | Validated via MCP `validate_vpa`; external reference only |
| created_at | TIMESTAMPTZ | |

### consent_records
Consent scope per merchant (payments, khata, credit, seasonal).

| Column | Type | Notes |
|--------|------|-------|
| id | UUID PK | |
| merchant_id | UUID FK → merchants | |
| scope | TEXT | payments, khata, credit, seasonal |
| granted_at | TIMESTAMPTZ | |
| revoked_at | TIMESTAMPTZ | |
| version | TEXT | |

### events
Local event bus. Soundbox events, webhook ingests, WhatsApp actions, system alerts.

| Column | Type | Notes |
|--------|------|-------|
| id | UUID PK | |
| shop_id | UUID FK → shops | |
| source | TEXT | soundbox, webhook, whatsapp, system, mcp |
| type | TEXT | payment_received, fake_payment, low_battery, etc. |
| payload | JSONB | Arbitrary event data |
| occurred_at | TIMESTAMPTZ | |
| processed_at | TIMESTAMPTZ | |

### bills
Local bill record created from photo OCR or POS entry. Links to Paytm only if the customer paid via Paytm.

| Column | Type | Notes |
|--------|------|-------|
| id | UUID PK | |
| shop_id | UUID FK → shops | |
| customer_id | UUID FK → customers | |
| paytm_order_id | TEXT | External ref to Paytm order (if Paytm payment) |
| paytm_txn_id | TEXT | External ref to Paytm transaction (if Paytm payment) |
| amount | NUMERIC(12,2) | Bill total |
| payment_mode | TEXT | paytm_upi, paytm_wallet, card, cash, other_upi |
| status | TEXT | PENDING, PAID, FAILED |
| bill_photo_url | TEXT | |
| extracted_items | JSONB | OCR line items |
| price_rise_flag | BOOLEAN | Default false |
| missed_scheme_flag | BOOLEAN | Default false |
| reviewed_at | TIMESTAMPTZ | |
| created_at | TIMESTAMPTZ | |

### khata_entries
Local credit ledger ("udhaar"). Purely local — Paytm does not know about this debt.

| Column | Type | Notes |
|--------|------|-------|
| id | UUID PK | |
| shop_id | UUID FK → shops | |
| customer_id | UUID FK → customers | |
| customer_name | TEXT | |
| customer_phone | TEXT | |
| amount | NUMERIC(12,2) | Amount owed |
| status | TEXT | owed, partially_paid, paid |
| due_date | DATE | |
| reminder_sent_at | TIMESTAMPTZ | |
| paytm_link_url | TEXT | Payment link URL from MCP `create_payment_link` |
| whatsapp_sent_at | TIMESTAMPTZ | |
| created_at | TIMESTAMPTZ | |

### khata_payments
Payments made against a khata entry. May link to an external Paytm transaction if paid via Paytm link.

| Column | Type | Notes |
|--------|------|-------|
| id | UUID PK | |
| khata_entry_id | UUID FK → khata_entries | |
| paytm_txn_id | TEXT | External ref if paid via Paytm |
| paytm_link_id | TEXT | External ref if paid via Paytm payment link |
| amount | NUMERIC(12,2) | |
| paid_at | TIMESTAMPTZ | |

### stock_items
Local inventory. No Paytm equivalent.

| Column | Type | Notes |
|--------|------|-------|
| id | UUID PK | |
| shop_id | UUID FK → shops | |
| sku | TEXT | |
| name | TEXT | |
| category | TEXT | |
| batch_no | TEXT | |
| expiry_date | DATE | From GS1 or photo-read or merchant entry |
| qty_on_hand | INTEGER | Default 0 |
| reorder_level | INTEGER | Default 0 |
| unit_cost | NUMERIC(12,2) | |
| selling_price | NUMERIC(12,2) | |
| gs1_barcode | TEXT | EAN-13 (no expiry encoded) |
| gs1_datamatrix | TEXT | GS1 DataMatrix / 128 (has batch + expiry) |
| price_rise_flag | BOOLEAN | Default false |
| missed_scheme_flag | BOOLEAN | Default false |
| created_at | TIMESTAMPTZ | |
| updated_at | TIMESTAMPTZ | |

### stock_movements
Every stock change. `ref_type`/`ref_id` link back to a bill, sale, manual adjustment, or reorder draft.

| Column | Type | Notes |
|--------|------|-------|
| id | UUID PK | |
| stock_item_id | UUID FK → stock_items | |
| type | TEXT | IN, OUT, ADJUST |
| ref_type | TEXT | bill, sale, manual, reorder |
| ref_id | TEXT | Bill id, sale id, etc. |
| qty | INTEGER | |
| cost_at_movement | NUMERIC(12,2) | |
| created_at | TIMESTAMPTZ | |

### daily_hisaab
Closing aggregate per shop per day. Computed from bills + khata collections.

| Column | Type | Notes |
|--------|------|-------|
| id | UUID PK | |
| shop_id | UUID FK → shops | |
| hisaab_date | DATE UNIQUE | |
| sales_total | NUMERIC(12,2) | |
| cash_total | NUMERIC(12,2) | |
| upi_total | NUMERIC(12,2) | |
| khata_collected | NUMERIC(12,2) | |
| low_stock_count | INTEGER | |
| alert_summary | JSONB | |
| created_at | TIMESTAMPTZ | |

### reorder_drafts
Draft restock orders awaiting merchant approval. Distributor VPA validated via Paytm MCP.

| Column | Type | Notes |
|--------|------|-------|
| id | UUID PK | |
| shop_id | UUID FK → shops | |
| stock_item_id | UUID FK → stock_items | |
| distributor_vpa | TEXT | Validated via MCP `validate_vpa` |
| suggested_qty | INTEGER | |
| suggested_discount_pct | INTEGER | For expiry items |
| status | TEXT | pending, approved, sent, rejected |
| approved_by | TEXT | |
| sent_at | TIMESTAMPTZ | |
| created_at | TIMESTAMPTZ | |

### pnl_snapshots
Computed P&L snapshot. Revenue is Paytm-only unless cash sales are manually entered.

| Column | Type | Notes |
|--------|------|-------|
| id | UUID PK | |
| shop_id | UUID FK → shops | |
| snapshot_date | DATE | |
| revenue_in | NUMERIC(12,2) | Paytm sales (labelled as such) |
| cogs_out | NUMERIC(12,2) | |
| stock_value | NUMERIC(12,2) | |
| margin_by_category | JSONB | |
| forecast_next_7d | JSONB | |
| created_at | TIMESTAMPTZ | |

### cash_flow_forecasts
Local cash-flow model. Inputs from bills, khata, stock movements.

| Column | Type | Notes |
|--------|------|-------|
| id | UUID PK | |
| shop_id | UUID FK → shops | |
| forecast_date | DATE | |
| expected_sales | NUMERIC(12,2) | |
| known_bills | NUMERIC(12,2) | |
| net_position | NUMERIC(12,2) | |
| is_tight_day | BOOLEAN | Default false |
| created_at | TIMESTAMPTZ | |

### credit_health
Computed from Paytm order history (via MCP) + local cash flow. Not stored in Paytm.

| Column | Type | Notes |
|--------|------|-------|
| id | UUID PK | |
| shop_id | UUID FK → shops UNIQUE | |
| score_band | TEXT | A, B, C, D |
| reasons | JSONB | Human-readable factors |
| updated_at | TIMESTAMPTZ | |

### loan_offers
Local loan matching engine output. Linked to credit health + cash flow forecast.

| Column | Type | Notes |
|--------|------|-------|
| id | UUID PK | |
| shop_id | UUID FK → shops | |
| lender | TEXT | |
| amount | NUMERIC(12,2) | |
| term_months | INTEGER | |
| apr | NUMERIC(5,2) | |
| repayment_obligation | NUMERIC(12,2) | |
| kfs_url | TEXT | |
| status | TEXT | matching, not_matched, viewing, handed_off |
| borrowing_check_flag | BOOLEAN | Default false |
| created_at | TIMESTAMPTZ | |

### device_health
Soundbox / EDC status. No Paytm equivalent

| Column | Type | Notes |
|--------|------|-------|
| id | UUID PK | |
| shop_id | UUID FK → shops | |
| device_type | TEXT | soundbox, edc |
| battery_level | INTEGER | |
| network_status | TEXT | |
| announcement_status | TEXT | |
| volume_level | INTEGER | |
| last_seen_at | TIMESTAMPTZ | |
| ticket_id | TEXT | |
| status | TEXT | |

### fake_payment_alerts
Flags where local `bills` status disagrees with Paytm `fetch_order_status` via MCP.

| Column | Type | Notes |
|--------|------|-------|
| id | UUID PK | |
| shop_id | UUID FK → shops | |
| paytm_txn_id | TEXT | External ref |
| paytm_order_id | TEXT | External ref |
| amount | NUMERIC(12,2) | |
| alert_time | TIMESTAMPTZ | |
| acknowledged_at | TIMESTAMPTZ | |

---

## How a local Postgres row links to an external Paytm record

The link is **logical only** — enforced by your API code, not by a Postgres foreign key, because Paytm data is not present in your database.

```text
bills.paytm_order_id   ──▶  MCP: fetch_order_status(order_id=...)
bills.paytm_txn_id     ──▶  MCP: fetch_order_by_transaction_id(txn_id=...)
khata_payments.paytm_link_id ──▶  MCP: fetch_transactions_by_link_id(link_id=...)
khata_payments.paytm_txn_id  ──▶  MCP: fetch_order_status / transaction status
reorder_drafts.distributor_vpa ──▶  MCP: validate_vpa(vpa=...)
credit_health          ──▶  MCP: fetch_all_orders (compute score from history)
```

Example: A bill is created locally for ₹450, paid via Paytm UPI.

1. Your API inserts into `bills` with `paytm_order_id = 'ORD20260318002'`, `payment_mode = 'paytm_upi'`, `status = 'PENDING'`.
2. The agent/MCP calls `initiate_transaction` → gets `txnToken` → Paytm processes payment.
3. Webhook or agent polls `fetch_order_status(order_id='ORD20260318002')`.
4. Your API updates `bills.status = 'PAID'` where `paytm_order_id = 'ORD20260318002'`.

Postgres holds the merchant's books; Paytm holds the payment truth. They meet at the ID reference.

---

## Full backup: Postgres table schemas (DDL)

```sql
-- ============================================
-- Phase 0: Foundation
-- ============================================

CREATE TABLE merchants (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name           TEXT NOT NULL,
  phone          TEXT,
  paytm_mid      TEXT NOT NULL,      -- External reference only (Paytm dashboard)
  client_id      TEXT,
  staging_key    TEXT,
  language       TEXT DEFAULT 'en',
  demo_mode      BOOLEAN DEFAULT true,
  consent_status TEXT DEFAULT 'pending',
  created_at     TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE shops (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  merchant_id UUID REFERENCES merchants(id),
  name        TEXT NOT NULL,
  address     TEXT,
  gstin       TEXT,
  created_at  TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE customers (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  shop_id     UUID REFERENCES shops(id),
  name        TEXT,
  phone       TEXT,
  paytm_vpa   TEXT,                  -- External reference only (validated via MCP)
  created_at  TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE consent_records (
  id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  merchant_id UUID REFERENCES merchants(id),
  scope      TEXT NOT NULL,
  granted_at TIMESTAMPTZ,
  revoked_at TIMESTAMPTZ,
  version    TEXT
);

CREATE TABLE events (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  shop_id     UUID REFERENCES shops(id),
  source      TEXT NOT NULL,         -- soundbox, webhook, whatsapp, system, mcp
  type        TEXT NOT NULL,
  payload     JSONB,
  occurred_at TIMESTAMPTZ DEFAULT now(),
  processed_at TIMESTAMPTZ
);

-- ============================================
-- Phase 1: Know the shop
-- ============================================

CREATE TABLE bills (
  id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  shop_id            UUID REFERENCES shops(id),
  customer_id        UUID REFERENCES customers(id),
  paytm_order_id     TEXT,            -- External reference only (Paytm order)
  paytm_txn_id       TEXT,            -- External reference only (Paytm transaction)
  amount             NUMERIC(12,2) NOT NULL,
  payment_mode       TEXT,            -- paytm_upi, paytm_wallet, card, cash, other_upi
  status             TEXT DEFAULT 'PENDING',
  bill_photo_url     TEXT,
  extracted_items    JSONB,
  price_rise_flag    BOOLEAN DEFAULT false,
  missed_scheme_flag BOOLEAN DEFAULT false,
  reviewed_at        TIMESTAMPTZ,
  created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE khata_entries (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  shop_id      UUID REFERENCES shops(id),
  customer_id  UUID REFERENCES customers(id),
  customer_name TEXT NOT NULL,
  customer_phone TEXT,
  amount       NUMERIC(12,2) NOT NULL,
  status       TEXT DEFAULT 'owed',   -- owed, partially_paid, paid
  due_date     DATE,
  reminder_sent_at TIMESTAMPTZ,
  paytm_link_url TEXT,                -- From MCP create_payment_link
  whatsapp_sent_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE khata_payments (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  khata_entry_id UUID REFERENCES khata_entries(id),
  paytm_txn_id   TEXT,                -- External reference only
  paytm_link_id  TEXT,                -- External reference only
  amount         NUMERIC(12,2) NOT NULL,
  paid_at        TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE daily_hisaab (
  id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  shop_id          UUID REFERENCES shops(id),
  hisaab_date      DATE NOT NULL UNIQUE,
  sales_total      NUMERIC(12,2) DEFAULT 0,
  cash_total       NUMERIC(12,2) DEFAULT 0,
  upi_total        NUMERIC(12,2) DEFAULT 0,
  khata_collected  NUMERIC(12,2) DEFAULT 0,
  low_stock_count  INTEGER DEFAULT 0,
  alert_summary    JSONB,
  created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE fake_payment_alerts (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  shop_id      UUID REFERENCES shops(id),
  paytm_txn_id TEXT,                   -- External reference only
  paytm_order_id TEXT,                 -- External reference only
  amount       NUMERIC(12,2),
  alert_time   TIMESTAMPTZ DEFAULT now(),
  acknowledged_at TIMESTAMPTZ
);

-- ============================================
-- Phase 2: Smarter stock
-- ============================================

CREATE TABLE stock_items (
  id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  shop_id          UUID REFERENCES shops(id),
  sku              TEXT,
  name             TEXT NOT NULL,
  category         TEXT,
  batch_no         TEXT,
  expiry_date      DATE,
  qty_on_hand      INTEGER DEFAULT 0,
  reorder_level    INTEGER DEFAULT 0,
  unit_cost        NUMERIC(12,2),
  selling_price    NUMERIC(12,2),
  gs1_barcode      TEXT,                -- EAN-13 (no expiry encoded)
  gs1_datamatrix   TEXT,                -- GS1 DataMatrix / 128 (has batch + expiry)
  price_rise_flag  BOOLEAN DEFAULT false,
  missed_scheme_flag BOOLEAN DEFAULT false,
  created_at  TIMESTAMPTZ DEFAULT now(),
  updated_at  TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE stock_movements (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  stock_item_id  UUID REFERENCES stock_items(id),
  type           TEXT NOT NULL,        -- IN, OUT, ADJUST
  ref_type       TEXT NOT NULL,        -- bill, sale, manual, reorder
  ref_id         TEXT,
  qty            INTEGER NOT NULL,
  cost_at_movement NUMERIC(12,2),
  created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE reorder_drafts (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  shop_id      UUID REFERENCES shops(id),
  stock_item_id UUID REFERENCES stock_items(id),
  distributor_vpa TEXT,                -- Validated via MCP validate_vpa
  suggested_qty INTEGER,
  suggested_discount_pct INTEGER,       -- For expiry items
  status       TEXT DEFAULT 'pending', -- pending, approved, sent, rejected
  approved_by  TEXT,
  sent_at      TIMESTAMPTZ,
  created_at TIMESTAMPTZ DEFAULT now()
);

-- ============================================
-- Phase 3: See the money
-- ============================================

CREATE TABLE pnl_snapshots (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  shop_id        UUID REFERENCES shops(id),
  snapshot_date  DATE NOT NULL,
  revenue_in     NUMERIC(12,2) DEFAULT 0,   -- Paytm sales only (labelled)
  cogs_out       NUMERIC(12,2) DEFAULT 0,
  stock_value    NUMERIC(12,2) DEFAULT 0,
  margin_by_category JSONB,
  forecast_next_7d JSONB,
  created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE cash_flow_forecasts (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  shop_id        UUID REFERENCES shops(id),
  forecast_date  DATE NOT NULL,
  expected_sales NUMERIC(12,2) DEFAULT 0,
  known_bills    NUMERIC(12,2) DEFAULT 0,
  net_position   NUMERIC(12,2) DEFAULT 0,
  is_tight_day   BOOLEAN DEFAULT false,
  created_at TIMESTAMPTZ DEFAULT now()
);

-- ============================================
-- Phase 4: Credit
-- ============================================

CREATE TABLE credit_health (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  shop_id      UUID REFERENCES shops(id) UNIQUE,
  score_band   TEXT,                    -- A, B, C, D
  reasons      JSONB,
  updated_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE loan_offers (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  shop_id        UUID REFERENCES shops(id),
  lender         TEXT,
  amount         NUMERIC(12,2),
  term_months    INTEGER,
  apr            NUMERIC(5,2),
  repayment_obligation NUMERIC(12,2),
  kfs_url        TEXT,
  status         TEXT DEFAULT 'matching',
  borrowing_check_flag BOOLEAN DEFAULT false,
  created_at TIMESTAMPTZ DEFAULT now()
);

-- ============================================
-- Phase 6: Protect and support
-- ============================================

CREATE TABLE device_health (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  shop_id        UUID REFERENCES shops(id),
  device_type    TEXT,                -- soundbox, edc
  battery_level  INTEGER,
  network_status TEXT,
  announcement_status TEXT,
  volume_level   INTEGER,
  last_seen_at   TIMESTAMPTZ,
  ticket_id      TEXT,
  status         TEXT
);

-- ============================================
-- Indexes
-- ============================================

CREATE INDEX idx_orders_merchant ON orders IF EXISTS; -- placeholder only if you mirror orders locally

CREATE INDEX idx_bills_shop_date ON bills(shop_id, created_at);
CREATE INDEX idx_bills_paytm_order ON bills(paytm_order_id);
CREATE INDEX idx_bills_paytm_txn ON bills(paytm_txn_id);

CREATE INDEX idx_khata_entries_shop ON khata_entries(shop_id, status);
CREATE INDEX idx_khata_payments_entry ON khata_payments(khata_entry_id);
CREATE INDEX idx_khata_payments_paytm_link ON khata_payments(paytm_link_id);
CREATE INDEX idx_khata_payments_paytm_txn ON khata_payments(paytm_txn_id);

CREATE INDEX idx_stock_items_shop ON stock_items(shop_id);
CREATE INDEX idx_stock_movements_item ON stock_movements(stock_item_id, created_at);

CREATE INDEX idx_daily_hisaab_shop_date ON daily_hisaab(shop_id, hisaab_date);
CREATE INDEX idx_pnl_snapshots_shop ON pnl_snapshots(shop_id, snapshot_date);
CREATE INDEX idx_cash_flow_forecasts_shop ON cash_flow_forecasts(shop_id, forecast_date);
CREATE INDEX idx_credit_health_shop ON credit_health(shop_id);
CREATE INDEX idx_loan_offers_shop ON loan_offers(shop_id, status);
CREATE INDEX idx_device_health_shop ON device_health(shop_id);
CREATE INDEX idx_events_shop_occurred ON events(shop_id, occurred_at);
CREATE INDEX idx_fake_payment_alerts_shop ON fake_payment_alerts(shop_id);
```

### Notes on what is intentionally NOT in Postgres

- **Paytm orders / transactions** — fetched live via MCP (`fetch_all_orders`, `fetch_order_status`). Only IDs stored locally as references.
- **Paytm refunds** — fetched live via MCP (`fetch_refund_list`, `fetch_refund_status`).
- **Paytm settlements** — fetched live via MCP (`fetch_settlements_by_date`, `fetch_settlement_orders`).
- **Paytm payment links** — created/fetched via MCP (`create_payment_link`, `fetch_payment_links`); only URL/link_id stored locally on `khata_entries`.
- **Paytm subscriptions** — managed via MCP; only referenced if you build recurring-collection features.
- **Paytm QR codes** — generated via MCP (`create_qr_code`); only referenced locally if needed.

Your API layer accepts `paytm_order_id`, `paytm_txn_id`, etc. as query params, calls MCP to get the live Paytm state, then merges it with local Postgres data before returning to the merchant frontend.

---

## Backup tables — local Postgres equivalent when Paytm staging is unavailable

These tables mirror the data that would normally come from Paytm via MCP tools. Use these **only as a fallback**: if you don't have staging credentials or the MCP server is unreachable, your API can read from these local tables instead of calling Paytm. Once you have staging access, switch to live MCP calls and treat these as read-only seed/mock data.

Each backup table includes `source` (`mcp` or `local_mock`) so your API can flag where the data came from.

### backup_paytm_orders
Mirrors `fetch_all_orders` / `fetch_order_status` — the list of orders Paytm knows about.

| Column | Type | Notes |
|--------|------|-------|
| id | UUID PK | |
| paytm_order_id | TEXT UNIQUE | Paytm orderId |
| paytm_mid | TEXT | Merchant ID |
| paytm_txn_id | TEXT | Paytm transaction id (once initiated) |
| amount | NUMERIC(12,2) | Order amount |
| currency | TEXT | Default INR |
| payment_mode | TEXT | UPI, Wallet, Card |
| status | TEXT | PENDING, SUCCESS, FAILED, CANCELLED |
| txn_token | TEXT | From `initiate_transaction` |
| created_at | TIMESTAMPTZ | |
| updated_at | TIMESTAMPTZ | |
| source | TEXT | `mcp` or `local_mock` |

### backup_paytm_transactions
Mirrors `initiate_transaction` / `process_transaction` / `fetch_order_by_transaction_id` — the transaction lifecycle.

| Column | Type | Notes |
|--------|------|-------|
| id | UUID PK | |
| paytm_txn_id | TEXT UNIQUE | Paytm txnId |
| paytm_order_id | TEXT | Links to backup_paytm_orders |
| paytm_mid | TEXT | Merchant ID |
| amount | NUMERIC(12,2) | |
| payment_mode | TEXT | UPI, Wallet, Card |
| status | TEXT | INITIATED, PROCESSING, SUCCESS, FAILED |
| txn_token | TEXT | From initiate_transaction |
| response_json | JSONB | Raw Paytm response |
| created_at | TIMESTAMPTZ | |
| updated_at | TIMESTAMPTZ | |
| source | TEXT | `mcp` or `local_mock` |

### backup_paytm_refunds
Mirrors `fetch_refund_list` / `initiate_refund` / `fetch_refund_status`.

| Column | Type | Notes |
|--------|------|-------|
| id | UUID PK | |
| paytm_ref_id | TEXT UNIQUE | Unique refund id (merchant-generated) |
| paytm_order_id | TEXT | Links to backup_paytm_orders |
| paytm_txn_id | TEXT | Links to backup_paytm_transactions |
| amount | NUMERIC(12,2) | Refund amount |
| preferred_destination | TEXT | TO_INSTANT, etc. |
| status | TEXT | INITIATED, SUCCESS, FAILED, PENDING |
| failure_reason | TEXT | |
| created_at | TIMESTAMPTZ | |
| updated_at | TIMESTAMPTZ | |
| source | TEXT | `mcp` or `local_mock` |

### backup_paytm_settlements
Mirrors `fetch_settlements_by_date` / `fetch_settlement_orders` / `export_orders_xlsx`.

| Column | Type | Notes |
|--------|------|-------|
| id | UUID PK | |
| paytm_settlement_id | TEXT UNIQUE | Settlement batch id |
| settled_date | DATE | Date settled |
| summary_type | TEXT | bill_list or transaction_list |
| total_amount | NUMERIC(12,2) | |
| txn_count | INTEGER | |
| file_url | TEXT | Export URL |
| created_at | TIMESTAMPTZ | |
| source | TEXT | `mcp` or `local_mock` |

### backup_paytm_payment_links
Mirrors `create_payment_link` / `update_payment_link` / `fetch_payment_links` / `fetch_transactions_by_link_id`.

| Column | Type | Notes |
|--------|------|-------|
| id | UUID PK | |
| paytm_link_id | TEXT UNIQUE | Link id from Paytm |
| paytm_mid | TEXT | Merchant ID |
| customer_name | TEXT | |
| customer_email | TEXT | |
| customer_phone | TEXT | |
| amount | NUMERIC(12,2) | |
| expiry_time | TIMESTAMPTZ | |
| status | TEXT | ACTIVE, EXPIRED, COMPLETED, CANCELLED |
| created_at | TIMESTAMPTZ | |
| updated_at | TIMESTAMPTZ | |
| source | TEXT | `mcp` or `local_mock` |

### backup_paytm_link_transactions
Mirrors transactions tied to a payment link (from `fetch_transactions_by_link_id`).

| Column | Type | Notes |
|--------|------|-------|
| id | UUID PK | |
| paytm_link_id | TEXT | Links to backup_paytm_payment_links |
| paytm_order_id | TEXT | |
| paytm_txn_id | TEXT | |
| amount | NUMERIC(12,2) | |
| status | TEXT | SUCCESS, FAILED, PENDING |
| created_at | TIMESTAMPTZ | |
| source | TEXT | `mcp` or `local_mock` |

### backup_paytm_subscriptions
Mirrors `fetch_subscription_status` / `initiate_subscription` / `cancel_subscription` / `update_subscription_status`.

| Column | Type | Notes |
|--------|------|-------|
| id | UUID PK | |
| paytm_subscription_id | TEXT UNIQUE | |
| paytm_mid | TEXT | Merchant ID |
| customer_name | TEXT | |
| amount | NUMERIC(12,2) | |
| frequency | TEXT | Monthly, Quarterly, etc. |
| status | TEXT | ACTIVE, PAUSED, CANCELLED, EXPIRED |
| next_due_date | DATE | |
| created_at | TIMESTAMPTZ | |
| updated_at | TIMESTAMPTZ | |
| source | TEXT | `mcp` or `local_mock` |

### backup_paytm_qr_codes
Mirrors `create_qr_code`.

| Column | Type | Notes |
|--------|------|-------|
| id | UUID PK | |
| paytm_qr_id | TEXT UNIQUE | |
| paytm_order_id | TEXT | Links to backup_paytm_orders |
| amount | NUMERIC(12,2) | |
| type | TEXT | STATIC, DYNAMIC |
| status | TEXT | ACTIVE, EXPIRED, SCANNED |
| qr_image_url | TEXT | |
| created_at | TIMESTAMPTZ | |
| source | TEXT | `mcp` or `local_mock` |

### DDL for backup tables

```sql
-- ============================================
-- Backup: Paytm equivalents (local fallback)
-- ============================================

CREATE TABLE backup_paytm_orders (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  paytm_order_id TEXT NOT NULL UNIQUE,
  paytm_mid      TEXT,
  paytm_txn_id   TEXT,
  amount         NUMERIC(12,2) NOT NULL,
  currency       TEXT DEFAULT 'INR',
  payment_mode   TEXT,
  status         TEXT DEFAULT 'PENDING',
  txn_token      TEXT,
  created_at     TIMESTAMPTZ DEFAULT now(),
  updated_at     TIMESTAMPTZ DEFAULT now(),
  source         TEXT DEFAULT 'local_mock' CHECK (source IN ('mcp', 'local_mock'))
);

CREATE TABLE backup_paytm_transactions (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  paytm_txn_id   TEXT NOT NULL UNIQUE,
  paytm_order_id TEXT,
  paytm_mid      TEXT,
  amount         NUMERIC(12,2) NOT NULL,
  payment_mode   TEXT,
  status         TEXT DEFAULT 'INITIATED',
  txn_token      TEXT,
  response_json  JSONB,
  created_at     TIMESTAMPTZ DEFAULT now(),
  updated_at     TIMESTAMPTZ DEFAULT now(),
  source         TEXT DEFAULT 'local_mock' CHECK (source IN ('mcp', 'local_mock'))
);

CREATE TABLE backup_paytm_refunds (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  paytm_ref_id   TEXT NOT NULL UNIQUE,
  paytm_order_id TEXT,
  paytm_txn_id   TEXT,
  amount         NUMERIC(12,2) NOT NULL,
  preferred_destination TEXT,
  status         TEXT DEFAULT 'INITIATED',
  failure_reason TEXT,
  created_at     TIMESTAMPTZ DEFAULT now(),
  updated_at     TIMESTAMPTZ DEFAULT now(),
  source         TEXT DEFAULT 'local_mock' CHECK (source IN ('mcp', 'local_mock'))
);

CREATE TABLE backup_paytm_settlements (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  paytm_settlement_id TEXT NOT NULL UNIQUE,
  settled_date   DATE NOT NULL,
  summary_type   TEXT,
  total_amount   NUMERIC(12,2),
  txn_count      INTEGER,
  file_url       TEXT,
  created_at     TIMESTAMPTZ DEFAULT now(),
  source         TEXT DEFAULT 'local_mock' CHECK (source IN ('mcp', 'local_mock'))
);

CREATE TABLE backup_paytm_payment_links (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  paytm_link_id  TEXT NOT NULL UNIQUE,
  paytm_mid      TEXT,
  customer_name  TEXT,
  customer_email TEXT,
  customer_phone TEXT,
  amount         NUMERIC(12,2),
  expiry_time    TIMESTAMPTZ,
  status         TEXT DEFAULT 'ACTIVE',
  created_at     TIMESTAMPTZ DEFAULT now(),
  updated_at     TIMESTAMPTZ DEFAULT now(),
  source         TEXT DEFAULT 'local_mock' CHECK (source IN ('mcp', 'local_mock'))
);

CREATE TABLE backup_paytm_link_transactions (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  paytm_link_id  TEXT NOT NULL,
  paytm_order_id TEXT,
  paytm_txn_id   TEXT,
  amount         NUMERIC(12,2),
  status         TEXT DEFAULT 'PENDING',
  created_at     TIMESTAMPTZ DEFAULT now(),
  source         TEXT DEFAULT 'local_mock' CHECK (source IN ('mcp', 'local_mock'))
);

CREATE TABLE backup_paytm_subscriptions (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  paytm_subscription_id TEXT NOT NULL UNIQUE,
  paytm_mid      TEXT,
  customer_name  TEXT,
  amount         NUMERIC(12,2),
  frequency      TEXT,
  status         TEXT DEFAULT 'ACTIVE',
  next_due_date  DATE,
  created_at     TIMESTAMPTZ DEFAULT now(),
  updated_at     TIMESTAMPTZ DEFAULT now(),
  source         TEXT DEFAULT 'local_mock' CHECK (source IN ('mcp', 'local_mock'))
);

CREATE TABLE backup_paytm_qr_codes (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  paytm_qr_id    TEXT NOT NULL UNIQUE,
  paytm_order_id TEXT,
  amount         NUMERIC(12,2),
  type           TEXT,
  status         TEXT DEFAULT 'ACTIVE',
  qr_image_url   TEXT,
  created_at     TIMESTAMPTZ DEFAULT now(),
  source         TEXT DEFAULT 'local_mock' CHECK (source IN ('mcp', 'local_mock'))
);

-- Indexes for backup tables

CREATE INDEX idx_backup_orders_mid ON backup_paytm_orders(paytm_mid, created_at);
CREATE INDEX idx_backup_txn_order ON backup_paytm_transactions(paytm_order_id);
CREATE INDEX idx_backup_refund_order ON backup_paytm_refunds(paytm_order_id);
CREATE INDEX idx_backup_settlement_date ON backup_paytm_settlements(settled_date);
CREATE INDEX idx_backup_link_status ON backup_paytm_payment_links(status);
CREATE INDEX idx_backup_link_txn_link ON backup_paytm_link_transactions(paytm_link_id);
CREATE INDEX idx_backup_sub_status ON backup_paytm_subscriptions(status);
CREATE INDEX idx_backup_qr_order ON backup_paytm_qr_codes(paytm_order_id);
```

### How your API uses these

| MCP tool (live) | Fallback table | When to use fallback |
|-----------------|----------------|----------------------|
| `fetch_all_orders` | `backup_paytm_orders` | No staging MID / MCP unreachable |
| `fetch_order_status` | `backup_paytm_orders` / `backup_paytm_transactions` | Same |
| `initiate_transaction` / `process_transaction` | `backup_paytm_transactions` | Same |
| `fetch_refund_list` / `initiate_refund` / `fetch_refund_status` | `backup_paytm_refunds` | Same |
| `fetch_settlements_by_date` / `fetch_settlement_orders` | `backup_paytm_settlements` | Settlement API is production-only anyway |
| `create_payment_link` / `fetch_payment_links` / `fetch_transactions_by_link_id` | `backup_paytm_payment_links` / `backup_paytm_link_transactions` | Same |
| `fetch_subscription_status` / `initiate_subscription` / `cancel_subscription` / `update_subscription_status` | `backup_paytm_subscriptions` | Same |
| `create_qr_code` | `backup_paytm_qr_codes` | Same |

Your API service layer should check `source` on each row: if `mcp`, the data came from live Paytm; if `local_mock`, it is synthetic fallback data. UI can show a badge like "Latest data from Paytm" vs "Demo data (staging unavailable)".

---

If this looks right, I can scaffold the FastAPI models + SQLAlchemy (or raw SQL) + seed data for Sunita & Raju next.