"""Orchestrator: generate all fixture data in dependency order and load Postgres.

Order:
  shops -> customers -> stock_items -> stock_movements(grn) -> prices/mrp_history
  -> orders(bills + invoice_items) -> khata_* -> reorder_drafts
  -> daily_hisaab/pnl/cash_flow -> credit_health/loan_offers/device_health
  -> backup_paytm_* (mock mirror when staging unavailable)
"""

from __future__ import annotations

from decimal import Decimal
import json
import random
from datetime import date, timedelta

from .config import SEED_DAYS, SEED_RNG_SEED, USE_PAYTM_STAGING, DEMO_MERCHANTS
from .entities import demo_shops
from .seed_data import (
    gen_shops, gen_customers, gen_stock_items, gen_stock_movements,
    gen_prices, gen_orders, gen_reorder_drafts, gen_pnl, gen_cash_flow,
    gen_credit_health, gen_loan_offers, gen_device_health,
)
from .backup_paytm import generate_all as gen_backup_paytm

# DDL matching columns produced by each generator. JSON-typed columns store
# dict/list payloads as JSONB; everything else uses TEXT/NUMERIC/TIMESTAMP.
DDL: dict[str, str] = {
    "merchants": """
        CREATE TABLE IF NOT EXISTS merchants (
            id TEXT PRIMARY KEY,
            name TEXT, phone TEXT, city TEXT, state TEXT, pincode TEXT,
            gstin TEXT, paytm_mid TEXT, category TEXT, language TEXT,
            demo_mode BOOLEAN, lat DOUBLE PRECISION, lng DOUBLE PRECISION,
            customer_tilt JSONB, created_at TIMESTAMP
        )
    """,
    "customers": """
        CREATE TABLE IF NOT EXISTS customers (
            id TEXT PRIMARY KEY, name TEXT, phone TEXT, segment TEXT,
            age INTEGER, segment_avg_ticket DOUBLE PRECISION, visit_prob DOUBLE PRECISION,
            dow_bias JSONB, seasonal_tilt JSONB, preferred_shop TEXT,
            loyalty INTEGER, created_at TIMESTAMP
        )
    """,
    "stock_items": """
        CREATE TABLE IF NOT EXISTS stock_items (
            id TEXT PRIMARY KEY, name TEXT, name_hi TEXT, aliases TEXT,
            category TEXT, hsn TEXT, gst_rate DOUBLE PRECISION, mrp DOUBLE PRECISION,
            cost DOUBLE PRECISION, unit TEXT, threshold INTEGER, supplier INTEGER,
            tags TEXT, popularity DOUBLE PRECISION, mode TEXT, base TEXT,
            loose_unit_price DOUBLE PRECISION, pack_size INTEGER,
            parent_pack_id TEXT, shelf_life_days INTEGER, stock INTEGER,
            created_at TIMESTAMP
        )
    """,
    "stock_movements": """
        CREATE TABLE IF NOT EXISTS stock_movements (
            id TEXT PRIMARY KEY, shop_id TEXT, item_id TEXT,
            movement_type TEXT, qty INTEGER, unit TEXT,
            purchase_price DOUBLE PRECISION, total_amount DOUBLE PRECISION,
            supplier_name TEXT, batch_no TEXT, expiry_at TIMESTAMP,
            created_at TIMESTAMP
        )
    """,
    "products_prices": """
        CREATE TABLE IF NOT EXISTS products_prices (
            id TEXT PRIMARY KEY, shop_id TEXT, item_id TEXT,
            mrp DOUBLE PRECISION, selling_price DOUBLE PRECISION,
            effective_from DATE, effective_to DATE
        )
    """,
    "mrp_history": """
        CREATE TABLE IF NOT EXISTS mrp_history (
            id TEXT PRIMARY KEY, shop_id TEXT, item_id TEXT,
            old_mrp DOUBLE PRECISION, new_mrp DOUBLE PRECISION,
            reason TEXT, changed_at TIMESTAMP
        )
    """,
    "bills": """
        CREATE TABLE IF NOT EXISTS bills (
            id TEXT PRIMARY KEY, shop_id TEXT, customer_id TEXT,
            order_date TIMESTAMP, payment_mode TEXT,
            subtotal DOUBLE PRECISION, cgst DOUBLE PRECISION, sgst DOUBLE PRECISION,
            grand_total DOUBLE PRECISION, discount DOUBLE PRECISION,
            order_source TEXT, bill_photo_url TEXT,
            paytm_link_id TEXT, paytm_order_id TEXT, paytm_txn_id TEXT,
            paytm_link_url TEXT
        )
    """,
    "invoice_items": """
        CREATE TABLE IF NOT EXISTS invoice_items (
            id TEXT PRIMARY KEY, invoice_id TEXT, item_id TEXT,
            qty INTEGER, unit TEXT, rate DOUBLE PRECISION,
            gst_rate DOUBLE PRECISION, line_total DOUBLE PRECISION
        )
    """,
    "khata_entries": """
        CREATE TABLE IF NOT EXISTS khata_entries (
            id TEXT PRIMARY KEY, shop_id TEXT, customer_id TEXT,
            invoice_id TEXT, type TEXT, amount DOUBLE PRECISION,
            balance DOUBLE PRECISION, created_at TIMESTAMP
        )
    """,
    "khata_payments": """
        CREATE TABLE IF NOT EXISTS khata_payments (
            id TEXT PRIMARY KEY, khata_entry_id TEXT, shop_id TEXT,
            customer_id TEXT, amount DOUBLE PRECISION, mode TEXT,
            paid_at TIMESTAMP, note TEXT
        )
    """,
    "reorder_drafts": """
        CREATE TABLE IF NOT EXISTS reorder_drafts (
            id TEXT PRIMARY KEY, shop_id TEXT, item_id TEXT,
            suggested_qty INTEGER, supplier TEXT, status TEXT,
            notes TEXT, created_at TIMESTAMP
        )
    """,
    "pnl_snapshots": """
        CREATE TABLE IF NOT EXISTS pnl_snapshots (
            id TEXT PRIMARY KEY, shop_id TEXT, for_date DATE,
            revenue DOUBLE PRECISION, expenses DOUBLE PRECISION,
            created_at TIMESTAMP
        )
    """,
    "cash_flow_forecasts": """
        CREATE TABLE IF NOT EXISTS cash_flow_forecasts (
            id TEXT PRIMARY KEY, shop_id TEXT, for_date DATE,
            inflow DOUBLE PRECISION, outflow DOUBLE PRECISION,
            created_at TIMESTAMP
        )
    """,
    "credit_health": """
        CREATE TABLE IF NOT EXISTS credit_health (
            id TEXT PRIMARY KEY, shop_id TEXT, score INTEGER,
            udhaar_outstanding DOUBLE PRECISION, repay_rate DOUBLE PRECISION,
            created_at TIMESTAMP
        )
    """,
    "loan_offers": """
        CREATE TABLE IF NOT EXISTS loan_offers (
            id TEXT PRIMARY KEY, shop_id TEXT, amount DOUBLE PRECISION,
            rate DOUBLE PRECISION, tenure_months INTEGER, status TEXT,
            created_at TIMESTAMP
        )
    """,
    "device_health": """
        CREATE TABLE IF NOT EXISTS device_health (
            id TEXT PRIMARY KEY, shop_id TEXT, device_id TEXT,
            battery INTEGER, last_sync TIMESTAMP, status TEXT,
            created_at TIMESTAMP
        )
    """,
    "backup_paytm_orders": """
        CREATE TABLE IF NOT EXISTS backup_paytm_orders (
            id TEXT PRIMARY KEY, order_id TEXT, merchant_mid TEXT,
            amount DOUBLE PRECISION, currency TEXT, status TEXT,
            source TEXT, created_at TIMESTAMP
        )
    """,
    "backup_paytm_transactions": """
        CREATE TABLE IF NOT EXISTS backup_paytm_transactions (
            id TEXT PRIMARY KEY, txn_id TEXT, order_id TEXT,
            amount DOUBLE PRECISION, payment_mode TEXT, status TEXT,
            source TEXT, created_at TIMESTAMP
        )
    """,
    "backup_paytm_refunds": """
        CREATE TABLE IF NOT EXISTS backup_paytm_refunds (
            id TEXT PRIMARY KEY, refund_id TEXT, txn_id TEXT,
            amount DOUBLE PRECISION, status TEXT, reason TEXT,
            source TEXT, created_at TIMESTAMP
        )
    """,
    "backup_paytm_settlements": """
        CREATE TABLE IF NOT EXISTS backup_paytm_settlements (
            id TEXT PRIMARY KEY, settlement_id TEXT, merchant_mid TEXT,
            settled_date DATE, amount DOUBLE PRECISION, status TEXT,
            source TEXT, created_at TIMESTAMP
        )
    """,
    "backup_paytm_payment_links": """
        CREATE TABLE IF NOT EXISTS backup_paytm_payment_links (
            id TEXT PRIMARY KEY, link_id TEXT, merchant_mid TEXT,
            amount DOUBLE PRECISION, status TEXT, created_at TIMESTAMP,
            source TEXT
        )
    """,
    "backup_paytm_subscriptions": """
        CREATE TABLE IF NOT EXISTS backup_paytm_subscriptions (
            id TEXT PRIMARY KEY, subscription_id TEXT, merchant_mid TEXT,
            amount DOUBLE PRECISION, status TEXT, source TEXT,
            created_at TIMESTAMP
        )
    """,
    "backup_paytm_qr_codes": """
        CREATE TABLE IF NOT EXISTS backup_paytm_qr_codes (
            id TEXT PRIMARY KEY, qr_id TEXT, merchant_mid TEXT,
            amount DOUBLE PRECISION, status TEXT, source TEXT,
            created_at TIMESTAMP
        )
    """,
}


def daykey(d: date) -> str:
    return d.strftime("%Y%m%d")


def build(rng: random.Random | None = None, txn_cap: int | None = None, days: int | None = None) -> dict:
    """Full linked dataset. Returns dict of table_name -> rows."""
    if rng is None:
        rng = random.Random(SEED_RNG_SEED)
    if txn_cap is None:
        from .config import SEED_TXN_COUNT
        txn_cap = SEED_TXN_COUNT
    if days is None:
        days = SEED_DAYS

    start = date.today() - timedelta(days=days)

    shops = gen_shops(rng)
    customers = gen_customers(rng, shops)
    stock_items = gen_stock_items(rng)
    movements = gen_stock_movements(rng, shops, stock_items, start)
    prices, mrp_history = gen_prices(rng, stock_items, shops, start)

    orders_out = gen_orders(rng, shops, customers, stock_items, start, days, txn_cap)

    reorders = gen_reorder_drafts(rng, shops, stock_items, start + timedelta(days=days - 1))
    pnl_rows = gen_pnl(rng, shops, start, days)
    cash_rows = gen_cash_flow(rng, shops, start, days)
    credit_rows = gen_credit_health(rng, shops)
    loan_rows = gen_loan_offers(rng, shops)
    device_rows = gen_device_health(rng, shops)

    data = {
        "merchants": shops,
        "customers": customers,
        "stock_items": stock_items,
        "stock_movements": movements,
        "products_prices": prices,
        "mrp_history": mrp_history,
        "bills": orders_out["invoices"],
        "invoice_items": orders_out["invoice_items"],
        "khata_entries": orders_out["khata_entries"],
        "khata_payments": orders_out["khata_payments"],
        "reorder_drafts": reorders,
        "pnl_snapshots": pnl_rows,
        "cash_flow_forecasts": cash_rows,
        "credit_health": credit_rows,
        "loan_offers": loan_rows,
        "device_health": device_rows,
        "generated_orders": orders_out["generated"],
    }

    if not USE_PAYTM_STAGING:
        paytm = gen_backup_paytm(rng, shops, txn_cap=txn_cap, days=days)
        data.update({
            "backup_paytm_orders": paytm["orders"],
            "backup_paytm_transactions": paytm["transactions"],
            "backup_paytm_refunds": paytm["refunds"],
            "backup_paytm_settlements": paytm["settlements"],
            "backup_paytm_payment_links": paytm["links"],
            "backup_paytm_subscriptions": paytm["subscriptions"],
            "backup_paytm_qr_codes": paytm["qr_codes"],
        })

        # Link bills to mock Paytm records (source='mock'). Staging mode leaves
        # these as None — MCP fills them at runtime.
        links = data["backup_paytm_payment_links"]
        txns = data["backup_paytm_transactions"]
        pm_orders = data["backup_paytm_orders"]
        if links and txns and pm_orders:
            for inv in orders_out["invoices"]:
                roll = rng.random()
                if roll < 0.25 and links:
                    inv["paytm_link_id"] = rng.choice(links)["link_id"]
                    inv["paytm_link_url"] = f"https://paytm.com/links/{inv['paytm_link_id']}"
                elif roll < 0.45 and pm_orders:
                    inv["paytm_order_id"] = rng.choice(pm_orders)["order_id"]
                elif roll < 0.60 and txns:
                    inv["paytm_txn_id"] = rng.choice(txns)["txn_id"]

    return data


def write_fixtures(data: dict, path: str = "seeding/fixtures.json"):
    """Dump fixtures as JSON (handy for offline inspection / CI)."""
    import os
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, default=str)
    return path


def insert_into_postgres(conn, data: dict):
    """Insert every table into Postgres using psycopg2. JSON columns serialized as text."""
    try:
        import psycopg2
        from psycopg2.extras import Json
    except ImportError as exc:  # pragma: no cover - environment dependency
        raise RuntimeError("psycopg2 not installed; pip install psycopg2-binary") from exc

    cur = conn.cursor()
    # Ensure tables exist before inserting
    for table in DDL:
        cur.execute(DDL[table])
    conn.commit()

    tables = [
        "merchants", "customers", "stock_items", "stock_movements",
        "products_prices", "mrp_history", "bills", "invoice_items",
        "khata_entries", "khata_payments", "reorder_drafts",
        "pnl_snapshots", "cash_flow_forecasts", "credit_health",
        "loan_offers", "device_health",
    ]
    if not USE_PAYTM_STAGING:
        tables += [
            "backup_paytm_orders", "backup_paytm_transactions",
            "backup_paytm_refunds", "backup_paytm_settlements",
            "backup_paytm_payment_links", "backup_paytm_subscriptions",
            "backup_paytm_qr_codes",
        ]

    for table in tables:
        rows = data.get(table, [])
        if not rows:
            continue
        cols = list(rows[0].keys())
        placeholders = ", ".join(["%s"] * len(cols))
        col_sql = ", ".join(f'"{c}"' for c in cols)
        sql = f'INSERT INTO "{table}" ({col_sql}) VALUES ({placeholders})'
        for row in rows:
            vals = []
            for c in cols:
                v = row[c]
                if isinstance(v, (dict, list)):
                    vals.append(Json(v))
                else:
                    vals.append(v)
            cur.execute(sql, vals)
    conn.commit()
    cur.close()


__all__ = ["build", "write_fixtures", "insert_into_postgres"]