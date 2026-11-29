"""CLI entry point for seeding Postgres.

Modes (controlled by env + flags):
  USE_PAYTM_STAGING=false (default)  -> local mock backup_paytm_* tables only
  USE_PAYTM_STAGING=true             -> attempt real Paytm staging MCP calls
                                          (fallbacks to mocks on any failure)

Env:
  DATABASE_URL        Postgres connection string (Aiven)
  DATABASE_PASSWORD   appended if not already in DATABASE_URL
  SEED_TXN_COUNT      number of invoices to generate (default 400)
  SEED_DAYS           history depth in days (default 45)
  SEED_RNG_SEED       deterministic seed (default 20261129)
  SEED_RESET=true     drop & recreate tables before seeding

Flags:
  --reset         drop & recreate schema first
  --txn N         override SEED_TXN_COUNT
  --days N        override SEED_DAYS
  --fixtures      also dump fixtures.json
  --dry-run       generate in memory, print counts, do not touch Postgres
"""

from __future__ import annotations

import argparse
import os
import sys

from .config import (
    USE_PAYTM_STAGING, DATABASE_URL, DATABASE_PASSWORD, SEED_TXN_COUNT,
    SEED_DAYS, SEED_RNG_SEED, SEED_RESET, DEMO_MERCHANTS,
)
from .orchestrator import build, insert_into_postgres, write_fixtures


def _connect(database_url: str | None, password: str | None):
    try:
        import psycopg2
    except ImportError as exc:
        raise RuntimeError("psycopg2 not installed; pip install psycopg2-binary") from exc

    if not database_url:
        raise RuntimeError("DATABASE_URL env var is required to write to Postgres")
    url = database_url
    if password and "password=" not in url.lower() and "://" in url:
        # crude injection of password into a URL missing it
        from urllib.parse import urlparse, urlunparse
        p = urlparse(url)
        p = p._replace(netloc=f"{p.username or 'postgres'}:{password}@{p.hostname}:{p.port or 5432}")
        url = urlunparse(p)
    return psycopg2.connect(url)


def _execute_file(cur, path: str):
    with open(path, "r", encoding="utf-8") as f:
        cur.execute(f.read())


def reset_schema(conn):
    """Drop all app tables (idempotent) — safe to re-run."""
    cur = conn.cursor()
    cur.execute("""
        DROP TABLE IF EXISTS invoice_items CASCADE;
        DROP TABLE IF EXISTS khata_payments CASCADE;
        DROP TABLE IF EXISTS khata_entries CASCADE;
        DROP TABLE IF EXISTS bills CASCADE;
        DROP TABLE IF EXISTS products_prices CASCADE;
        DROP TABLE IF EXISTS mrp_history CASCADE;
        DROP TABLE IF EXISTS stock_movements CASCADE;
        DROP TABLE IF EXISTS stock_items CASCADE;
        DROP TABLE IF EXISTS customers CASCADE;
        DROP TABLE IF EXISTS merchants CASCADE;
        DROP TABLE IF EXISTS reorder_drafts CASCADE;
        DROP TABLE IF EXISTS pnl_snapshots CASCADE;
        DROP TABLE IF EXISTS cash_flow_forecasts CASCADE;
        DROP TABLE IF EXISTS credit_health CASCADE;
        DROP TABLE IF EXISTS loan_offers CASCADE;
        DROP TABLE IF EXISTS device_health CASCADE;
        DROP TABLE IF EXISTS backup_paytm_orders CASCADE;
        DROP TABLE IF EXISTS backup_paytm_transactions CASCADE;
        DROP TABLE IF EXISTS backup_paytm_refunds CASCADE;
        DROP TABLE IF EXISTS backup_paytm_settlements CASCADE;
        DROP TABLE IF EXISTS backup_paytm_payment_links CASCADE;
        DROP TABLE IF EXISTS backup_paytm_subscriptions CASCADE;
        DROP TABLE IF EXISTS backup_paytm_qr_codes CASCADE;
    """)
    conn.commit()
    cur.close()


def apply_schema(conn):
    """Run the canonical DDL (should match docs/Postgres Schema — Non-Paytm Data.md)."""
    ddl = """
CREATE TABLE IF NOT EXISTS merchants (
    id              TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    phone           TEXT,
    city            TEXT,
    state           TEXT,
    pincode         TEXT,
    gstin           TEXT,
    paytm_mid       TEXT,
    category        TEXT,
    language        TEXT DEFAULT 'en-IN',
    demo_mode       BOOLEAN DEFAULT false,
    lat             DOUBLE PRECISION,
    lng             DOUBLE PRECISION,
    created_at      TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS customers (
    id               TEXT PRIMARY KEY,
    name             TEXT NOT NULL,
    phone            TEXT,
    segment          TEXT,
    age              INTEGER,
    segment_avg_ticket DOUBLE PRECISION,
    visit_prob       DOUBLE PRECISION,
    dow_bias         JSONB,
    seasonal_tilt    JSONB,
    preferred_shop   TEXT REFERENCES merchants(id),
    loyalty          INTEGER,
    created_at       TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS stock_items (
    id                 INTEGER PRIMARY KEY,
    name               TEXT NOT NULL,
    name_hi            TEXT,
    aliases            JSONB,
    category           TEXT,
    hsn                TEXT,
    gst_rate           DOUBLE PRECISION,
    mrp                DOUBLE PRECISION,
    cost               DOUBLE PRECISION,
    unit               TEXT,
    threshold          INTEGER,
    supplier           INTEGER,
    tags               JSONB,
    popularity         DOUBLE PRECISION,
    mode               TEXT,
    base               TEXT,
    loose_unit_price   DOUBLE PRECISION,
    pack_size          INTEGER,
    parent_pack_id     INTEGER REFERENCES stock_items(id),
    shelf_life_days    INTEGER,
    created_at         TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS stock_movements (
    id                TEXT PRIMARY KEY,
    shop_id           TEXT REFERENCES merchants(id),
    item_id           INTEGER REFERENCES stock_items(id),
    movement_type     TEXT,          -- 'in' / 'out' / 'adjust' / 'expired'
    qty               DOUBLE PRECISION,
    unit              TEXT,
    purchase_price    DOUBLE PRECISION,
    total_amount      DOUBLE PRECISION,
    supplier_name     TEXT,
    batch_no          TEXT,
    expiry_at         TIMESTAMPTZ,
    created_at        TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS products_prices (
    id             TEXT PRIMARY KEY,
    shop_id        TEXT REFERENCES merchants(id),
    item_id        INTEGER REFERENCES stock_items(id),
    mrp            DOUBLE PRECISION,
    selling_price  DOUBLE PRECISION,
    effective_from DATE,
    effective_to   DATE
);

CREATE TABLE IF NOT EXISTS mrp_history (
    id          TEXT PRIMARY KEY,
    shop_id     TEXT REFERENCES merchants(id),
    item_id     INTEGER REFERENCES stock_items(id),
    old_mrp     DOUBLE PRECISION,
    new_mrp     DOUBLE PRECISION,
    reason      TEXT,
    changed_at  TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS bills (
    id             TEXT PRIMARY KEY,
    shop_id        TEXT REFERENCES merchants(id),
    customer_id    TEXT REFERENCES customers(id),
    order_date     TIMESTAMPTZ,
    payment_mode   TEXT,
    subtotal       DOUBLE PRECISION,
    cgst           DOUBLE PRECISION,
    sgst           DOUBLE PRECISION,
    grand_total    DOUBLE PRECISION,
    discount       DOUBLE PRECISION DEFAULT 0,
    order_source   TEXT DEFAULT 'pos',
    paytm_link_id  TEXT,      -- logical ref to Paytm (no FK)
    paytm_order_id TEXT,      -- logical ref to Paytm order (no FK)
    paytm_txn_id   TEXT       -- logical ref to Paytm transaction (no FK)
);

CREATE TABLE IF NOT EXISTS invoice_items (
    id         TEXT PRIMARY KEY,
    invoice_id TEXT REFERENCES bills(id),
    item_id    INTEGER REFERENCES stock_items(id),
    qty        DOUBLE PRECISION,
    unit       TEXT,
    rate       DOUBLE PRECISION,
    gst_rate   DOUBLE PRECISION,
    line_total DOUBLE PRECISION
);

CREATE TABLE IF NOT EXISTS khata_entries (
    id          TEXT PRIMARY KEY,
    shop_id     TEXT REFERENCES merchants(id),
    customer_id TEXT REFERENCES customers(id),
    invoice_id  TEXT REFERENCES bills(id),
    type        TEXT,              -- credit_sale / manual_advance / writeoff
    amount      DOUBLE PRECISION,
    balance     DOUBLE PRECISION,
    created_at  TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS khata_payments (
    id             TEXT PRIMARY KEY,
    khata_entry_id TEXT REFERENCES khata_entries(id),
    shop_id        TEXT REFERENCES merchants(id),
    customer_id    TEXT REFERENCES customers(id),
    amount         DOUBLE PRECISION,
    mode           TEXT,          -- upi / cash / card
    paid_at        TIMESTAMPTZ,
    note           TEXT
);

CREATE TABLE IF NOT EXISTS reorder_drafts (
    id           TEXT PRIMARY KEY,
    shop_id      TEXT REFERENCES merchants(id),
    item_id      INTEGER REFERENCES stock_items(id),
    suggested_qty INTEGER,
    supplier     INTEGER,
    status       TEXT,              -- pending / approved / ordered
    notes        TEXT,
    created_at   TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS pnl_snapshots (
    id         TEXT PRIMARY KEY,
    shop_id    TEXT REFERENCES merchants(id),
    for_date   DATE,
    revenue    DOUBLE PRECISION,
    expenses   DOUBLE PRECISION,
    created_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS cash_flow_forecasts (
    id         TEXT PRIMARY KEY,
    shop_id    TEXT REFERENCES merchants(id),
    for_date   DATE,
    inflow     DOUBLE PRECISION,
    outflow    DOUBLE PRECISION,
    created_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS credit_health (
    id                TEXT PRIMARY KEY,
    shop_id           TEXT REFERENCES merchants(id),
    score             INTEGER,
    udhaar_outstanding DOUBLE PRECISION,
    repay_rate        DOUBLE PRECISION,
    created_at        TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS loan_offers (
    id             TEXT PRIMARY KEY,
    shop_id        TEXT REFERENCES merchants(id),
    amount         DOUBLE PRECISION,
    rate           DOUBLE PRECISION,
    tenure_months  INTEGER,
    status         TEXT,
    created_at     TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS device_health (
    id         TEXT PRIMARY KEY,
    shop_id    TEXT REFERENCES merchants(id),
    device_id  TEXT,
    battery    INTEGER,
    last_sync  TIMESTAMPTZ,
    status     TEXT,
    created_at TIMESTAMPTZ
);

-- Backup mirror of Paytm MCP records (source: 'mock' unless real staging works)
CREATE TABLE IF NOT EXISTS backup_paytm_orders (
    id           TEXT PRIMARY KEY,
    order_id     TEXT,
    merchant_mid TEXT,
    amount       DOUBLE PRECISION,
    currency     TEXT DEFAULT 'INR',
    status       TEXT,
    source       TEXT DEFAULT 'mock',
    created_at   TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS backup_paytm_transactions (
    id           TEXT PRIMARY KEY,
    txn_id       TEXT,
    order_id     TEXT,
    amount       DOUBLE PRECISION,
    payment_mode TEXT,
    status       TEXT,
    source       TEXT DEFAULT 'mock',
    created_at   TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS backup_paytm_refunds (
    id           TEXT PRIMARY KEY,
    refund_id    TEXT,
    txn_id       TEXT,
    amount       DOUBLE PRECISION,
    status       TEXT,
    reason       TEXT,
    source       TEXT DEFAULT 'mock',
    created_at   TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS backup_paytm_settlements (
    id            TEXT PRIMARY KEY,
    settlement_id TEXT,
    merchant_mid  TEXT,
    settled_date  DATE,
    amount        DOUBLE PRECISION,
    status        TEXT,
    source        TEXT DEFAULT 'mock',
    created_at    TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS backup_paytm_payment_links (
    id           TEXT PRIMARY KEY,
    link_id      TEXT,
    merchant_mid TEXT,
    amount       DOUBLE PRECISION,
    status       TEXT,
    created_at   TIMESTAMPTZ,
    source       TEXT DEFAULT 'mock'
);
CREATE TABLE IF NOT EXISTS backup_paytm_subscriptions (
    id              TEXT PRIMARY KEY,
    subscription_id TEXT,
    merchant_mid    TEXT,
    amount          DOUBLE PRECISION,
    status          TEXT,
    source          TEXT DEFAULT 'mock',
    created_at      TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS backup_paytm_qr_codes (
    id         TEXT PRIMARY KEY,
    qr_id      TEXT,
    merchant_mid TEXT,
    amount     DOUBLE PRECISION,
    status     TEXT,
    source     TEXT DEFAULT 'mock',
    created_at TIMESTAMPTZ
);
"""
    cur = conn.cursor()
    cur.execute(ddl)
    conn.commit()
    cur.close()


def index_schema(conn):
    cur = conn.cursor()
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_bills_shop_date ON bills(shop_id, order_date);
        CREATE INDEX IF NOT EXISTS idx_bills_customer ON bills(customer_id);
        CREATE INDEX IF NOT EXISTS idx_invoice_items_invoice ON invoice_items(invoice_id);
        CREATE INDEX IF NOT EXISTS idx_invoice_items_item ON invoice_items(item_id);
        CREATE INDEX IF NOT EXISTS idx_khata_shop_customer ON khata_entries(shop_id, customer_id);
        CREATE INDEX IF NOT EXISTS idx_stock_cat ON stock_items(category);
        CREATE INDEX IF NOT EXISTS idx_movements_shop_item ON stock_movements(shop_id, item_id, created_at);
        CREATE INDEX IF NOT EXISTS idx_prices_shop_item ON products_prices(shop_id, item_id);
        CREATE INDEX IF NOT EXISTS idx_paytm_txn_order ON backup_paytm_transactions(order_id);
        CREATE INDEX IF NOT EXISTS idx_paytm_orders_mid ON backup_paytm_orders(merchant_mid);
        CREATE INDEX IF NOT EXISTS idx_paytm_links_mid ON backup_paytm_payment_links(merchant_mid);
        CREATE INDEX IF NOT EXISTS idx_paytm_subs_mid ON backup_paytm_subscriptions(merchant_mid);
    """)
    conn.commit()
    cur.close()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Seed Paytm Saakh Postgres fixtures")
    parser.add_argument("--reset", action="store_true", help="drop & recreate tables first")
    parser.add_argument("--txn", type=int, default=None, help="override SEED_TXN_COUNT")
    parser.add_argument("--days", type=int, default=None, help="override SEED_DAYS")
    parser.add_argument("--fixtures", action="store_true", help="also write seeding/fixtures.json")
    parser.add_argument("--dry-run", action="store_true", help="generate + report; no DB writes")
    args = parser.parse_args(argv)

    rng_seed = SEED_RNG_SEED
    txn_cap = args.txn if args.txn is not None else SEED_TXN_COUNT
    days = args.days if args.days is not None else SEED_DAYS

    print(f"[seed] mode={'PAYTM_STAGING' if USE_PAYTM_STAGING else 'MOCK_BACKUP'}")
    print(f"[seed] txn_cap={txn_cap} days={days} seed={rng_seed}")

    data = build(txn_cap=txn_cap, days=days)
    counts = {k: (len(v) if isinstance(v, list) else v) for k, v in data.items()}
    print("[seed] generated counts:")
    for k, v in sorted(counts.items()):
        print(f"    {k:28s} {v}")

    if args.fixtures:
        p = write_fixtures(data)
        print(f"[seed] fixtures written to {p}")

    if args.dry_run:
        print("[seed] dry-run complete — no database changes")
        return 0

    conn = _connect(DATABASE_URL, DATABASE_PASSWORD)
    try:
        if args.reset or SEED_RESET:
            print("[seed] resetting schema...")
            reset_schema(conn)
        apply_schema(conn)
        index_schema(conn)
        insert_into_postgres(conn, data)
        print("[seed] inserted into Postgres — done")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())