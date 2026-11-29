"""Seed the Saakh SQLite database.

Run from API/:
    python -m seeding.seed --reset                 SEED_MERCHANTS merchants (default 10), 2 years each
    python -m seeding.seed --reset --merchants 4   Sunita, Raju, Gupta, Shinde only (fast; used by tests)
    python -m seeding.seed --dry-run --merchants 4 generate and count rows, write nothing

After a successful build the file is also copied to <db>.seed (the pristine copy that
POST /demo/reset restores in seconds).
"""

from __future__ import annotations

import argparse
import shutil
import sqlite3
import sys
import time
from pathlib import Path

from . import config
from .generate import TABLE_ORDER, CountSink, Gen

SCHEMA = config.API_DIR / "db" / "schema.sql"


def pristine_path(path: Path) -> Path:
    return path.with_name(path.name + ".seed")


def split_schema() -> tuple[str, str]:
    """(tables, indexes): indexes are built after the bulk load, which is much faster."""
    tables, indexes = [], []
    # Strip "--" comments first: some contain semicolons. (schema.sql has no "--" inside string literals.)
    sql = "\n".join(line.split("--", 1)[0] for line in SCHEMA.read_text(encoding="utf-8").splitlines())
    for stmt in sql.split(";"):
        body = stmt.strip()
        if body:
            (indexes if body.upper().startswith("CREATE INDEX") else tables).append(body + ";")
    return "\n".join(tables), "\n".join(indexes)


class SqliteSink:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self.counts: dict[str, int] = {}
        self._sql: dict[str, tuple[str, list[str]]] = {}

    def write(self, table: str, rows: list[dict]) -> None:
        cols = list(rows[0].keys())
        sql = f'INSERT INTO "{table}" ({", ".join(cols)}) VALUES ({", ".join("?" * len(cols))})'
        self.conn.executemany(sql, [tuple(r.get(c) for c in cols) for r in rows])
        self.counts[table] = self.counts.get(table, 0) + len(rows)


def remove_db(path: Path):
    for suffix in ("", "-wal", "-shm"):
        p = Path(str(path) + suffix)
        if p.exists():
            p.unlink()


# Each check returns the number of bad rows. Written as single aggregate passes so they finish
# on a multi-GB database.
CHECKS: list[tuple[str, str]] = [
    ("foreign keys", "SELECT COUNT(*) FROM pragma_foreign_key_check"),
    ("stock_items.qty_on_hand = SUM(stock_movements.qty)", """
        SELECT COUNT(*) FROM stock_items s
        LEFT JOIN (SELECT stock_item_id, SUM(qty) AS q FROM stock_movements GROUP BY stock_item_id) m
          ON m.stock_item_id = s.id
        WHERE s.qty_on_hand <> COALESCE(m.q, 0)"""),
    ("no negative stock", "SELECT COUNT(*) FROM stock_items WHERE qty_on_hand < 0"),
    ("itemised bill = SUM(bill_items)", """
        SELECT COUNT(*) FROM bills b
        JOIN (SELECT bill_id, SUM(line_total_paise) AS t FROM bill_items GROUP BY bill_id) i ON i.bill_id = b.id
        WHERE b.amount_paise <> i.t"""),
    ("Paytm bill has a SUCCESS txn for the same amount", """
        SELECT COUNT(*) FROM bills b LEFT JOIN backup_paytm_transactions t ON t.paytm_txn_id = b.paytm_txn_id
        WHERE b.payment_mode = 'paytm_upi'
          AND (t.id IS NULL OR t.status <> 'SUCCESS' OR t.amount_paise <> b.amount_paise)"""),
    ("non-Paytm bills carry no Paytm ids", """
        SELECT COUNT(*) FROM bills WHERE payment_mode <> 'paytm_upi'
          AND (paytm_txn_id IS NOT NULL OR paytm_order_id IS NOT NULL)"""),
    ("settlement = previous day's SUCCESS txns - refunds", """
        WITH tx AS (SELECT paytm_mid AS mid, substr(created_at, 1, 10) AS day, SUM(amount_paise) AS amt
                    FROM backup_paytm_transactions WHERE status = 'SUCCESS' GROUP BY 1, 2),
             rf AS (SELECT t.paytm_mid AS mid, substr(r.created_at, 1, 10) AS day, SUM(r.amount_paise) AS amt
                    FROM backup_paytm_refunds r JOIN backup_paytm_transactions t ON t.paytm_txn_id = r.paytm_txn_id
                    WHERE r.status = 'SUCCESS' GROUP BY 1, 2)
        SELECT COUNT(*) FROM backup_paytm_settlements s
        LEFT JOIN tx ON tx.mid = s.paytm_mid AND tx.day = date(s.settled_date, '-1 day')
        LEFT JOIN rf ON rf.mid = s.paytm_mid AND rf.day = date(s.settled_date, '-1 day')
        WHERE s.total_amount_paise <> COALESCE(tx.amt, 0) - COALESCE(rf.amt, 0)"""),
    ("paid khata entries are fully paid", """
        SELECT COUNT(*) FROM khata_entries k
        LEFT JOIN (SELECT khata_entry_id, SUM(amount_paise) AS p FROM khata_payments GROUP BY khata_entry_id) x
          ON x.khata_entry_id = k.id
        WHERE k.status = 'paid' AND k.amount_paise <> COALESCE(x.p, 0)"""),
]


def verify(conn: sqlite3.Connection) -> bool:
    ok = True
    for label, sql in CHECKS:
        bad = conn.execute(sql).fetchone()[0]
        print(f"  [{'ok' if bad == 0 else 'FAIL'}] {label}" + ("" if bad == 0 else f"  ({bad} rows)"), flush=True)
        ok &= bad == 0
    return ok


def demo_snapshot(conn: sqlite3.Connection, report: dict):
    D = config.DEMO_DATE.isoformat()
    shop, mid = report["sunita_shop_id"], report["sunita_mid"]
    q = lambda sql, *a: conn.execute(sql, a).fetchone()  # noqa: E731
    rs = lambda p: f"₹{(p or 0) / 100:,.0f}"  # noqa: E731

    y = q("SELECT total_amount_paise, txn_count FROM backup_paytm_settlements WHERE paytm_mid=? AND settled_date=?",
          mid, D) or (0, 0)
    sweets = q("SELECT qty_on_hand, reorder_level FROM stock_items WHERE shop_id=? AND sku='SWEET500'", shop)
    owed = q("SELECT COUNT(*), SUM(amount_paise) FROM khata_entries WHERE shop_id=? AND status='owed'", shop)
    oil = conn.execute("SELECT pb.bill_date, pbi.rate_paise FROM purchase_bill_items pbi JOIN purchase_bills pb "
                       "ON pb.id=pbi.purchase_bill_id WHERE pb.shop_id=? AND pbi.raw_name='Cooking oil, 1 L' "
                       "ORDER BY pb.bill_date DESC LIMIT 2", (shop,)).fetchall()
    avg30, tier2 = report["sunita_avg_daily_paytm_paise"], report["lender_a_tier2_min_avg_daily_paise"]
    print(f"\nDemo snapshot — Sunita, {D} {config.DEMO_TIME:%H:%M} (* = pinned)")
    print(f"  Yesterday on Paytm: {rs(y[0])} from {y[1]} payments")
    print(f"  Sweets boxes left: {sweets[0]} (reorder at {sweets[1]}) *")
    print(f"  Customers owe: {owed[0]} customers, {rs(owed[1])} *")
    if len(oil) == 2:
        print(f"  Oil rate: pending bill {rs(oil[0][1])}/L vs last bill {rs(oil[1][1])}/L *")
    print(f"  Avg daily Paytm (30d): {rs(avg30)}; Lender A ₹60,000 tier needs {rs(tier2)}/day (+{rs(tier2 - avg30)}) *")
    if "raju_mid" in report:
        print(f"  Raju: on Paytm since {report['raju_paytm_since']} -> 'not eligible yet' (lenders need 6 months)")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Seed the Paytm Saakh SQLite database")
    ap.add_argument("--reset", action="store_true", help="delete the database file first")
    ap.add_argument("--dry-run", action="store_true", help="generate and count rows; write nothing")
    ap.add_argument("--merchants", type=int, default=config.MERCHANTS,
                    help=f"how many merchants (default SEED_MERCHANTS={config.MERCHANTS}; max 50). "
                         "The first four are Sunita, Raju, Gupta, Shinde")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # ₹ on Windows consoles

    path = config.sqlite_path()
    started = time.monotonic()
    print(f"[seed] demo date {config.DEMO_DATE} {config.DEMO_TIME:%H:%M} IST, {config.HISTORY_DAYS} days of history, "
          f"seed {config.RNG_SEED}", flush=True)

    def progress(i, n, p):
        print(f"[seed] {i:>2}/{n} {p.shop} ({p.segment}) — {time.monotonic() - started:,.0f}s", flush=True)

    if args.dry_run:
        sink = CountSink()
        gen = Gen(sink)
        gen.run(args.merchants, progress)
        for table in TABLE_ORDER:
            print(f"    {table:32s} {sink.counts.get(table, 0):>10,}")
        print("[seed] dry run, nothing written")
        return 0

    if args.reset:
        remove_db(path)
    elif path.exists() and path.stat().st_size > 0:
        print(f"[seed] {path} already exists; use --reset to rebuild it", file=sys.stderr)
        return 1
    path.parent.mkdir(parents=True, exist_ok=True)
    tables_sql, indexes_sql = split_schema()
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode = OFF")
    conn.execute("PRAGMA synchronous = OFF")
    conn.execute("PRAGMA foreign_keys = OFF")  # checked once at the end instead
    conn.execute("PRAGMA cache_size = -200000")
    conn.executescript(tables_sql)

    sink = SqliteSink(conn)
    gen = Gen(sink)
    conn.execute("BEGIN")
    gen.run(args.merchants, progress)
    conn.commit()
    print("[seed] rows:")
    for table in TABLE_ORDER:
        print(f"    {table:32s} {sink.counts.get(table, 0):>10,}")
    print(f"[seed] building indexes — {time.monotonic() - started:,.0f}s", flush=True)
    conn.executescript(indexes_sql)
    conn.execute("ANALYZE")
    print("[seed] checks:", flush=True)
    ok = verify(conn)
    demo_snapshot(conn, gen.report)
    conn.execute("PRAGMA journal_mode = WAL")
    conn.close()

    if ok:
        shutil.copyfile(path, pristine_path(path))
    size = path.stat().st_size / 1e6
    print(f"\n[seed] wrote {path} ({size:,.0f} MB) in {time.monotonic() - started:,.0f}s"
          + ("" if ok else " — CHECKS FAILED, no pristine copy saved"))
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
