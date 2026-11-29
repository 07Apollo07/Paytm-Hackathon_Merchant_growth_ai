# API/db — database

`schema.sql` is the **canonical schema** (SQLite). It replaces the DDL in
`Postgres Schema — Non-Paytm Data.md`; that doc still explains the *why* (what Paytm
owns vs what we own, how IDs link), but where the two differ, `schema.sql` wins.

- Connection: `DATABASE_URL=sqlite:///./data/saakh.db` (relative to `API/`). The file is generated, gitignored, and rebuilt with `python -m seeding.seed --reset`.
- Every connection must run `PRAGMA foreign_keys = ON` and `PRAGMA journal_mode = WAL`.
- Keep SQL portable (go through SQLAlchemy in the API) so moving back to Postgres is a config change.

## Conventions

| Thing | Stored as | Why |
| --- | --- | --- |
| ids | `TEXT` uuid4 | SQLite has no UUID type |
| money | `INTEGER` paise, column ends in `_paise` | SQLite `NUMERIC` is floating point; paise never round |
| timestamps | `TEXT` ISO-8601 with `+05:30` | sortable, unambiguous |
| JSON | `TEXT`, query with `json_extract` | no JSONB in SQLite |
| booleans | `INTEGER` 0/1 with CHECK | |
| `paytm_*` columns | plain text, never FKs | Paytm records live outside our books |

## Changes from the Postgres doc's DDL

| Change | Reason |
| --- | --- |
| `bills` split into `purchase_bills` + `purchase_bill_items` (distributor bills, photo review) and `bills` + `bill_items` (customer sales) | The doc used one table for both; stock-in and sales need different fields |
| New `distributors` | Shree Traders etc.; reorder drafts and bill review need them |
| New `expenses` (rent, electricity, salary) | Cash-flow "next week is tight" needs dues Paytm never sees |
| New `lenders` (mock lending partners + rules JSON) | Loan matching needs stated lender criteria; offers reference a lender |
| `loan_offers`: + `lender_id`, `penal_charges`, `not_matched_reason`, `term_days`, per-day repayment | RBI: all 7 offer fields, and name lenders that didn't match |
| `credit_health`: + `eligible_amount_paise`, `paytm_months`, `nudge` | Eligibility and the "reach ₹60,000" nudge |
| `merchants`: − `client_id`, `staging_key`; + `paytm_since`, `segment` | No Paytm account (no secrets in the DB); console segments; lender tenure rules |
| `shops`: + `category`, `device_type`, `area`, `city`, `pincode`, `lat`, `lng` | Benchmarks, area intelligence, console |
| `customers`: + `payer_hash`, `whatsapp_opt_in` | Hashed payer IDs; message only opted-in customers |
| `stock_items`: + `distributor_id`, `unit`, `pack_size`, `mrp_paise`, `gst_rate_pct`, `shelf_life_days`; `UNIQUE(shop_id, sku)` | Reorders in pack sizes, expiry view |
| `stock_movements.type` + `EXPIRED`; `ref_type` + `purchase_bill`, `opening` | Expiry write-offs; opening stock |
| `khata_entries`: + `bill_id`, `source` | Credit sales vs voice/tap entries |
| `khata_payments`: + `mode` | Cash vs Paytm link vs UPI repayments |
| `bills.payment_mode` + `khata`; `status` + `CREDIT` | A sale on udhaar is neither paid nor failed |
| `daily_hisaab`: `UNIQUE(shop_id, hisaab_date)` (was `UNIQUE(hisaab_date)`) | Bug: allowed one row per date across all shops |
| `pnl_snapshots`, `cash_flow_forecasts`: unique per shop+date; forecast + `known_bills_detail` | Idempotent recompute; say *which* bills fall due |
| `device_health`: + `device_id`, `device_type` CHECK, `monthly_fee_paise` | Value report needs the fee |
| `fake_payment_alerts`: + `event_id`, `claimed_at` | Link the alert to the claim event |
| `events.source` + `app` | Merchant-app actions (e.g. "customer showed a paid screen") |
| `consent_records.scope` + `location` | Build plan: location needs its own consent |
| `backup_paytm_settlements` + `paytm_mid`; `backup_paytm_payment_links` + `link_url`; `backup_paytm_transactions` + `payer_hash` | Settlements per merchant; the link to send; win-back without raw VPAs |
| `source` values `mcp` / `local_mock` (seeder used `mock`) | Matches the doc's CHECK |
| Removed `CREATE INDEX idx_orders_merchant ON orders IF EXISTS;` | Invalid SQL; no `orders` table |
| `reorder_drafts`: + `batch_id`, `festival` | One draft order = all rows with the same `batch_id` (the API's `draftId`) |
| New `cash_sales_entries` | Cash sales the merchant adds by hand for the P&L (Paytm can't see cash) |
| `backup_paytm_payment_links`: + `link_type`, `link_name`, `link_description`; `backup_paytm_subscriptions`: + `cust_id`, `max_amount_paise`, `start_date`, `expiry_date`; `backup_paytm_qr_codes`: + `qr_data`; `backup_paytm_orders`: + `cust_id` | Fields Paytm's Link, Subscription, QR and Initiate Transaction APIs return |

## Computed tables (left empty by the seeder)

`daily_hisaab`, `pnl_snapshots`, `cash_flow_forecasts`, `credit_health`, `loan_offers`,
`reorder_drafts` belong to the API's engines (`API/app/saakh/engines.py`). Today the API computes
the views live and persists only what needs a stable id: `loan_offers` (one row per shop and lender,
so a hand-off can be recorded) and `reorder_drafts` (the festival draft, created once per festival).
