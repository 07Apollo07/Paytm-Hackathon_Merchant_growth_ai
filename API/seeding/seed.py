"""Seed the Saakh SQLite database.

Run from API/:
    python -m seeding.seed --dry-run      generate, print counts and demo numbers, write nothing
    python -m seeding.seed --reset        delete the db file, apply db/schema.sql, load, verify
    python -m seeding.seed --reset --fixtures   also write seeding/fixtures.json

Without --reset the target database must be empty (fresh file).
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from . import config
from .generate import TABLE_ORDER, build

SCHEMA = config.API_DIR / "db" / "schema.sql"


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def reset(path: Path):
    for suffix in ("", "-wal", "-shm"):
        p = Path(str(path) + suffix)
        if p.exists():
            p.unlink()


def load(conn: sqlite3.Connection, data: dict[str, list[dict]]):
    conn.executescript(SCHEMA.read_text(encoding="utf-8"))
    with conn:
        for table in TABLE_ORDER:
            rows = data.get(table) or []
            if not rows:
                continue
            cols = list(rows[0].keys())
            sql = f'INSERT INTO "{table}" ({", ".join(cols)}) VALUES ({", ".join("?" * len(cols))})'
            conn.executemany(sql, [tuple(r.get(c) for c in cols) for r in rows])


CHECKS: list[tuple[str, str]] = [
    ("foreign keys", "SELECT COUNT(*) FROM pragma_foreign_key_check"),
    ("stock_items.qty_on_hand = SUM(stock_movements.qty)", """
        SELECT COUNT(*) FROM stock_items s
        WHERE s.qty_on_hand <> (SELECT COALESCE(SUM(qty),0) FROM stock_movements m WHERE m.stock_item_id = s.id)"""),
    ("no negative stock", "SELECT COUNT(*) FROM stock_items WHERE qty_on_hand < 0"),
    ("itemised bill = SUM(bill_items)", """
        SELECT COUNT(*) FROM bills b
        WHERE EXISTS (SELECT 1 FROM bill_items i WHERE i.bill_id = b.id)
          AND b.amount_paise <> (SELECT SUM(line_total_paise) FROM bill_items i WHERE i.bill_id = b.id)"""),
    ("Paytm bill has a SUCCESS txn for the same amount", """
        SELECT COUNT(*) FROM bills b LEFT JOIN backup_paytm_transactions t ON t.paytm_txn_id = b.paytm_txn_id
        WHERE b.payment_mode = 'paytm_upi'
          AND (t.id IS NULL OR t.status <> 'SUCCESS' OR t.amount_paise <> b.amount_paise)"""),
    ("non-Paytm bills carry no Paytm ids", """
        SELECT COUNT(*) FROM bills WHERE payment_mode <> 'paytm_upi'
          AND (paytm_txn_id IS NOT NULL OR paytm_order_id IS NOT NULL)"""),
    ("settlement = previous day's SUCCESS txns - refunds", """
        SELECT COUNT(*) FROM backup_paytm_settlements s
        WHERE EXISTS (SELECT 1 FROM backup_paytm_transactions x WHERE x.paytm_mid = s.paytm_mid)
          AND s.total_amount_paise <>
            (SELECT COALESCE(SUM(amount_paise),0) FROM backup_paytm_transactions t
              WHERE t.paytm_mid = s.paytm_mid AND t.status = 'SUCCESS'
                AND substr(t.created_at,1,10) = date(s.settled_date,'-1 day'))
          - (SELECT COALESCE(SUM(r.amount_paise),0) FROM backup_paytm_refunds r
              JOIN backup_paytm_transactions t ON t.paytm_txn_id = r.paytm_txn_id
              WHERE t.paytm_mid = s.paytm_mid AND r.status = 'SUCCESS'
                AND substr(r.created_at,1,10) = date(s.settled_date,'-1 day'))"""),
    ("paid khata entries are fully paid", """
        SELECT COUNT(*) FROM khata_entries k WHERE k.status = 'paid'
          AND k.amount_paise <> (SELECT COALESCE(SUM(amount_paise),0) FROM khata_payments p WHERE p.khata_entry_id = k.id)"""),
]


def verify(conn: sqlite3.Connection) -> bool:
    ok = True
    for label, sql in CHECKS:
        bad = conn.execute(sql).fetchone()[0]
        print(f"  [{'ok' if bad == 0 else 'FAIL'}] {label}" + ("" if bad == 0 else f"  ({bad} rows)"))
        ok &= bad == 0
    return ok


def demo_snapshot(conn: sqlite3.Connection, report: dict):
    D = config.DEMO_DATE.isoformat()
    shop = report["sunita_shop_id"]
    mid = report["sunita_mid"]
    q = lambda sql, *a: conn.execute(sql, a).fetchone()  # noqa: E731
    rs = lambda p: f"₹{p / 100:,.0f}"  # noqa: E731

    y = q("SELECT COALESCE(SUM(amount_paise),0), COUNT(*) FROM backup_paytm_transactions "
          "WHERE paytm_mid=? AND status='SUCCESS' AND substr(created_at,1,10)=date(?,'-1 day')", mid, D)
    dow = q("""SELECT AVG(total) FROM (SELECT substr(created_at,1,10) d, SUM(amount_paise) total
               FROM backup_paytm_transactions WHERE paytm_mid=? AND status='SUCCESS'
                 AND substr(created_at,1,10) < date(?,'-1 day') AND substr(created_at,1,10) >= date(?,'-57 day')
                 AND strftime('%w', substr(created_at,1,10)) = strftime('%w', date(?,'-1 day'))
               GROUP BY d)""", mid, D, D, D)[0] or 0
    sweets = q("SELECT qty_on_hand, reorder_level FROM stock_items WHERE shop_id=? AND sku='SWEET500'", shop)
    owed = q("SELECT COUNT(*), SUM(amount_paise) FROM khata_entries WHERE shop_id=? AND status='owed'", shop)
    back = q("SELECT COALESCE(SUM(p.amount_paise),0) FROM khata_payments p JOIN khata_entries k "
             "ON k.id=p.khata_entry_id WHERE k.shop_id=? AND substr(p.paid_at,1,7)=substr(?,1,7)", shop, D)
    low = conn.execute("SELECT name, qty_on_hand, reorder_level FROM stock_items WHERE shop_id=? "
                       "AND qty_on_hand <= reorder_level ORDER BY qty_on_hand", (shop,)).fetchall()
    exp = conn.execute("SELECT name, expiry_date FROM stock_items WHERE shop_id=? "
                       "AND expiry_date <= date(?,'+2 day') ORDER BY expiry_date", (shop, D)).fetchall()
    oil = conn.execute("SELECT pb.bill_date, pbi.rate_paise FROM purchase_bill_items pbi JOIN purchase_bills pb "
                       "ON pb.id=pbi.purchase_bill_id WHERE pb.shop_id=? AND pbi.raw_name='Cooking oil, 1 L' "
                       "ORDER BY pb.bill_date DESC LIMIT 2", (shop,)).fetchall()
    due = conn.execute("""SELECT 'distributor bill', total_paise, due_date FROM purchase_bills
                            WHERE shop_id=? AND payment_status='unpaid' AND status='confirmed'
                              AND due_date BETWEEN ? AND date(?,'+7 day')
                          UNION ALL SELECT kind, amount_paise, due_date FROM expenses
                            WHERE shop_id=? AND paid_at IS NULL AND due_date BETWEEN ? AND date(?,'+7 day')
                          ORDER BY 3""", (shop, D, D, shop, D, D)).fetchall()
    avg30 = report["sunita_avg_daily_paytm_paise"]
    tier2 = report["lender_a_tier2_min_avg_daily_paise"]

    print(f"\nDemo snapshot — Sunita, {D} {config.DEMO_TIME:%H:%M} (generated, not pinned unless marked *)")
    pct = (y[0] / dow - 1) * 100 if dow else 0
    print(f"  Yesterday on Paytm: {rs(y[0])} from {y[1]} payments ({pct:+.0f}% vs usual same weekday {rs(dow)})")
    print(f"  Sweets boxes left: {sweets[0]} (reorder at {sweets[1]}) *   [adjust applied: {report['sweets_adjust_qty']:+d}]")
    print(f"  Customers owe: {owed[0]} customers, {rs(owed[1] or 0)} *   came back this month: {rs(back[0])}")
    print(f"  Low stock items: {len(low)} -> " + ", ".join(f"{n} {q_}/{r}" for n, q_, r in low[:8]))
    print(f"  Expiring within 2 days: " + (", ".join(f"{n} ({e})" for n, e in exp) or "none"))
    if len(oil) == 2:
        print(f"  Oil rate: pending bill {rs(oil[0][1])}/L vs last bill {rs(oil[1][1])}/L *")
    print("  Due in next 7 days: " + (", ".join(f"{k} {rs(a)} on {dd}" for k, a, dd in due) or "none"))
    print(f"  Avg daily Paytm (30d): {rs(avg30)}; Lender A ₹60,000 tier needs {rs(tier2)}/day "
          f"(+{rs(tier2 - avg30)}) *")
    print(f"  Fake-payment claim ₹340 at 11:42, no matching Paytm txn *")
    print(f"  Perishable units written off over history: {report['expired_units']}")
    r = q("SELECT COALESCE(SUM(amount_paise),0)/30 FROM backup_paytm_transactions WHERE paytm_mid=? "
          "AND status='SUCCESS' AND substr(created_at,1,10) BETWEEN date(?,'-30 day') AND date(?,'-1 day')",
          report["raju_mid"], D, D)[0]
    print(f"\nRaju: on Paytm since {report['raju_paytm_since']}; avg daily Paytm (30d) {rs(r)} "
          f"-> every lender needs 6+ months, so 'not eligible yet'")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Seed the Paytm Saakh SQLite database")
    ap.add_argument("--reset", action="store_true", help="delete the database file first")
    ap.add_argument("--dry-run", action="store_true", help="generate and report only")
    ap.add_argument("--fixtures", action="store_true", help="also write seeding/fixtures.json")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # ₹ on Windows consoles

    path = config.sqlite_path()
    print(f"[seed] demo date {config.DEMO_DATE} {config.DEMO_TIME:%H:%M} IST, seed {config.RNG_SEED}")
    data, report = build()
    print("[seed] rows:")
    for table in TABLE_ORDER:
        print(f"    {table:32s} {len(data[table]):>7}")

    if args.fixtures:
        out = Path(__file__).parent / "fixtures.json"
        out.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"[seed] fixtures -> {out}")

    if args.dry_run:
        conn = sqlite3.connect(":memory:")
        conn.execute("PRAGMA foreign_keys = ON")
    else:
        if args.reset:
            reset(path)
        elif path.exists() and path.stat().st_size > 0:
            print(f"[seed] {path} already exists; use --reset to rebuild it", file=sys.stderr)
            return 1
        conn = connect(path)
    load(conn, data)
    print("[seed] checks:")
    ok = verify(conn)
    demo_snapshot(conn, report)
    conn.close()
    print(f"\n[seed] {'dry run, nothing written' if args.dry_run else f'wrote {path}'}")
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
