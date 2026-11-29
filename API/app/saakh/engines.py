"""The rules engines. Plain code, no AI: every rupee figure the merchant sees is computed here.

Units: paise in, paise out. Views convert to rupee strings at the edge.
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import Connection

from .. import clock
from ..db import all_, insert, new_id, one, scalar, update
from .core import d, event, last_festival, months_between, next_festival, paytm_daily  # noqa: F401 (re-exported)

BORROWING_FLAG_PCT = 25          # repayment above this share of daily Paytm income triggers the check
NUDGE_WEEKS = 3                  # the 30-day average needs about 3 weeks of higher sales to move
EXPIRY_WINDOW_DAYS = 7
CATEGORY_GROUPS = {
    "staples": "Staples", "edible_oil": "Staples", "packaged_food": "Snacks", "confectionery": "Snacks",
    "festival": "Festive", "pooja": "Festive", "dairy": "Dairy & bakery", "dairy_packaged": "Dairy & bakery",
    "bakery": "Dairy & bakery", "eggs": "Dairy & bakery", "drinks": "Beverages", "beverages": "Beverages",
    "personal_care": "Home & care", "cleaning": "Home & care",
}


# ====================================================================== stock

def stock_rows(conn: Connection, shop_id: str) -> list[dict]:
    return all_(conn, "SELECT * FROM stock_items WHERE shop_id = :s ORDER BY name", s=shop_id)


def pending_bill_qty(conn: Connection, shop_id: str) -> dict[str, int]:
    """Units on distributor bills awaiting review: they're arriving, so they don't count as 'running low'."""
    rows = all_(conn, """SELECT i.stock_item_id, SUM(i.qty + i.free_qty) AS q FROM purchase_bill_items i
                         JOIN purchase_bills b ON b.id = i.purchase_bill_id
                         WHERE b.shop_id = :s AND b.status = 'pending_review' GROUP BY i.stock_item_id""", s=shop_id)
    return {r["stock_item_id"]: r["q"] for r in rows if r["stock_item_id"]}


# ====================================================================== checkout (barcode cart)

def _cart_warning(item: dict, qty: int) -> str | None:
    if qty > item["qty_on_hand"]:
        return "stock_below_zero"
    if item["qty_on_hand"] - qty < item["reorder_level"]:
        return "low_stock_after_sale"
    return None


def price_cart(conn: Connection, shop_id: str, lines: list[tuple[str, int]]) -> dict:
    """Barcodes → priced lines at the shelf price. Duplicates merge in first-scanned order."""
    merged: dict[str, int] = {}
    for code, qty in lines:
        merged[code] = merged.get(code, 0) + qty
    by_code = {r["gs1_barcode"]: r for r in all_(conn, "SELECT * FROM stock_items WHERE shop_id = :s "
                                                       "AND gs1_barcode IS NOT NULL", s=shop_id)}
    out, unknown = [], []
    for code, qty in merged.items():
        item = by_code.get(code)
        if not item:
            unknown.append(code)
        price = item["selling_price_paise"] if item else None
        out.append({"barcode": code, "item": item, "qty": qty, "unit_paise": price,
                    "total_paise": price * qty if item else None,
                    "warning": _cart_warning(item, qty) if item else "unknown_barcode"})
    return {"lines": out, "total_paise": sum(x["total_paise"] or 0 for x in out), "unknown": unknown}


class SaleError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def record_sale(conn: Connection, shop: dict, cart_id: str, lines: list[tuple[str, int]], mode: str,
                customer_id: str | None, source: str) -> dict:
    """The one sale step (Checkout button and checkout agent). Writes bill, items, stock OUT, khata.
    Over-selling floors stock at 0 with an ADJUST for the gap, so qty_on_hand == SUM(movements)."""
    shop_id = shop["shop_id"]
    for ev in all_(conn, "SELECT payload FROM events WHERE shop_id = :s AND type = 'sale_recorded'", s=shop_id):
        if json.loads(ev["payload"] or "{}").get("cartId") == cart_id:
            raise SaleError(409, "this cart was already checked out")
    merged: dict[str, int] = {}
    for item_id, qty in lines:
        merged[item_id] = merged.get(item_id, 0) + qty
    items = {r["id"]: r for r in all_(conn, "SELECT * FROM stock_items WHERE shop_id = :s", s=shop_id)}
    if any(i not in items for i in merged):
        raise SaleError(422, "item not in this shop's stock")
    cust = one(conn, "SELECT * FROM customers WHERE id = :c AND shop_id = :s", c=customer_id, s=shop_id)         if customer_id else None
    if customer_id and not cust:
        raise SaleError(422, "customer not found in this shop")
    if mode == "khata" and not cust:
        raise SaleError(422, "khata needs a customer")

    now = clock.ts()
    total = sum(items[i]["selling_price_paise"] * q for i, q in merged.items())
    bill = insert(conn, "bills", {"shop_id": shop_id, "customer_id": cust["id"] if cust else None,
                                  "paytm_order_id": None, "paytm_txn_id": None, "amount_paise": total,
                                  "payment_mode": mode, "status": "CREDIT" if mode == "khata" else "PAID",
                                  "created_at": now})
    sold, warnings = [], []
    for item_id, qty in merged.items():
        it = items[item_id]
        rate = it["selling_price_paise"]
        insert(conn, "bill_items", {"bill_id": bill["id"], "stock_item_id": item_id, "qty": qty,
                                    "rate_paise": rate, "line_total_paise": qty * rate})
        insert(conn, "stock_movements", {"stock_item_id": item_id, "type": "OUT", "ref_type": "sale",
                                         "ref_id": bill["id"], "qty": -qty,
                                         "cost_at_movement_paise": it["unit_cost_paise"], "created_at": now})
        left = it["qty_on_hand"] - qty
        if left < 0:  # the count was wrong: the goods were there
            insert(conn, "stock_movements", {"stock_item_id": item_id, "type": "ADJUST", "ref_type": "manual",
                                             "ref_id": bill["id"], "qty": -left,
                                             "cost_at_movement_paise": it["unit_cost_paise"], "created_at": now})
            warnings.append("stock_below_zero")
            left = 0
        elif left < it["reorder_level"]:
            warnings.append("low_stock_after_sale")
        update(conn, "stock_items", {"id": item_id}, {"qty_on_hand": left, "updated_at": now})
        sold.append({"id": item_id, "name": it["name"], "qty_on_hand": left, "low": left < it["reorder_level"]})
    if mode == "khata":
        opted = bool(cust["whatsapp_opt_in"])
        entry = insert(conn, "khata_entries", {
            "shop_id": shop_id, "customer_id": cust["id"], "bill_id": bill["id"], "customer_name": cust["name"],
            "customer_phone": cust["phone"], "amount_paise": total, "status": "owed", "source": "sale",
            "due_date": (clock.today() + timedelta(days=7)).isoformat(), "reminder_sent_at": None,
            "paytm_link_url": None, "whatsapp_sent_at": now if opted else None, "created_at": now})
        if opted:
            event(conn, shop_id, "whatsapp", "khata_confirmation_sent",
                  {"entryId": entry["id"], "customerId": cust["id"], "amount_paise": total})
    event(conn, shop_id, "app", "sale_recorded", {"cartId": cart_id, "billId": bill["id"], "source": source,
                                                   "lines": len(merged)})
    return {"bill_id": bill["id"], "total_paise": total, "items": sold, "warnings": sorted(set(warnings))}


def days_to(expiry: str | None, today: date) -> int | None:
    return None if not expiry else (d(expiry) - today).days


def expiry_discount_pct(days_left: int) -> int:
    return 25 if days_left <= 1 else 15 if days_left <= 3 else 10


def expiring(conn: Connection, shop_id: str, today: date) -> list[dict]:
    offered = {json.loads(e["payload"])["stockItemId"] + json.loads(e["payload"])["expiryDate"]
               for e in all_(conn, "SELECT payload FROM events WHERE shop_id = :s AND type = 'expiry_offer_sent'",
                             s=shop_id)}
    out = []
    for s in stock_rows(conn, shop_id):
        left = days_to(s["expiry_date"], today)
        if left is None or left < 0 or left > EXPIRY_WINDOW_DAYS or s["qty_on_hand"] <= 0:
            continue
        if (s["shelf_life_days"] or 0) <= 2:
            continue  # daily-fresh goods (milk) sell out every day; a discount offer makes no sense
        if s["id"] + s["expiry_date"] in offered:
            continue
        buyers = scalar(conn, """SELECT COUNT(DISTINCT c.id) FROM bill_items i JOIN bills b ON b.id = i.bill_id
                                 JOIN customers c ON c.id = b.customer_id
                                 WHERE i.stock_item_id = :i AND c.whatsapp_opt_in = 1
                                   AND b.created_at >= :since""",
                        i=s["id"], since=(today - timedelta(days=60)).isoformat())
        out.append({"row": s, "days": left, "discount": expiry_discount_pct(left), "optedIn": buyers})
    return sorted(out, key=lambda x: (x["days"], x["row"]["name"]))


def lowest_stock_item(conn: Connection, shop_id: str) -> dict | None:
    """Most short relative to its reorder level, ignoring items already on a bill awaiting review."""
    arriving = pending_bill_qty(conn, shop_id)
    low = [s for s in stock_rows(conn, shop_id)
           if s["qty_on_hand"] < s["reorder_level"] and s["id"] not in arriving]
    return min(low, key=lambda s: s["qty_on_hand"] / max(1, s["reorder_level"])) if low else None


# ====================================================================== sales

def sales_by_day(conn: Connection, shop_id: str, start: date, end: date) -> dict[date, int]:
    """All recorded sales (every payment mode) per day, from Saakh's own bills."""
    rows = all_(conn, """SELECT substr(created_at, 1, 10) AS day, SUM(amount_paise) AS total FROM bills
                         WHERE shop_id = :s AND substr(created_at, 1, 10) BETWEEN :a AND :b GROUP BY day""",
                s=shop_id, a=start.isoformat(), b=end.isoformat())
    return {d(r["day"]): r["total"] for r in rows}


def same_weekday_avg(totals: dict[date, int], day: date, weeks: int = 4) -> float:
    vals = [totals.get(day - timedelta(weeks=w), 0) for w in range(1, weeks + 1)]
    vals = [v for v in vals if v]
    return sum(vals) / len(vals) if vals else 0


# ====================================================================== credit / eligibility

async def eligibility(conn: Connection, shop: dict, today: date) -> dict:
    """Matches the shop against every lender's stated rules. Returns the raw facts in paise."""
    months = months_between(d(shop["paytm_since"]), today)
    daily = await paytm_daily(shop["paytm_mid"], today - timedelta(days=30), today - timedelta(days=1))
    days_with_sales = sum(1 for v in daily.values() if v[0] > 0)
    avg = sum(v[0] for v in daily.values()) / 30
    lenders = all_(conn, "SELECT * FROM lenders ORDER BY apr_pct, name")
    matched, unmatched, next_tiers = [], [], []
    for l in lenders:
        crit = json.loads(l["criteria"])
        tiers = sorted(crit["tiers"], key=lambda t: t["min_avg_daily_paise"])
        if months < crit["min_paytm_months"]:
            unmatched.append({"lender": l, "reason": {"kind": "months_on_paytm", "need": crit["min_paytm_months"],
                                                      "have": months}})
            continue
        ok = [t for t in tiers if avg >= t["min_avg_daily_paise"]]
        if not ok:
            unmatched.append({"lender": l, "reason": {"kind": "min_daily_sales", "need": tiers[0]["min_avg_daily_paise"]}})
            next_tiers += [(t, l) for t in tiers]
            continue
        best = max(ok, key=lambda t: t["max_amount_paise"])
        matched.append({"lender": l, "amount": best["max_amount_paise"]})
        next_tiers += [(t, l) for t in tiers if t["min_avg_daily_paise"] > avg]
    up_to = max((m["amount"] for m in matched), default=0)
    higher = sorted([(t, l) for t, l in next_tiers if t["max_amount_paise"] > up_to],
                    key=lambda tl: (tl[0]["min_avg_daily_paise"], -tl[0]["max_amount_paise"]))
    nudge = None
    if higher and matched:
        t, _ = higher[0]
        nudge = {"extra": max(0, t["min_avg_daily_paise"] - avg), "target": t["max_amount_paise"],
                 "progressPct": min(100, round(avg / t["min_avg_daily_paise"] * 100))}
    need_months = min((u["reason"]["need"] for u in unmatched if u["reason"]["kind"] == "months_on_paytm"),
                      default=None)
    return {"months": months, "avgDaily": avg, "daysWithSales": days_with_sales, "matched": matched,
            "unmatched": unmatched, "upTo": up_to, "lendersChecked": len(lenders), "nudge": nudge,
            "needMonths": need_months, "paytmSince": d(shop["paytm_since"])}


def repayment_per_day(amount: int, apr: float, term_days: int) -> int:
    """Flat-interest daily repayment estimate: principal plus APR for the term, spread over the term."""
    return round(amount * (1 + apr / 100 * term_days / 365) / term_days)


def sync_offers(conn: Connection, shop_id: str, elig: dict) -> list[dict]:
    """Keep one loan_offers row per lender for this shop (stable ids for hand-off)."""
    now = clock.ts()
    rows = []
    for m in elig["matched"] + elig["unmatched"]:
        l = m["lender"]
        is_match = "amount" in m
        existing = one(conn, "SELECT * FROM loan_offers WHERE shop_id = :s AND lender_id = :l", s=shop_id, l=l["id"])
        values = {
            "amount_paise": m.get("amount"), "term_days": l["term_days"] if is_match else None,
            "apr_pct": l["apr_pct"] if is_match else None,
            "repayment_obligation_paise": repayment_per_day(m["amount"], l["apr_pct"], l["term_days"]) if is_match else None,
            "penal_charges": l["penal_charges"] if is_match else None, "kfs_url": l["kfs_url"] if is_match else None,
            "not_matched_reason": None if is_match else json.dumps(m["reason"]),
        }
        share = values["repayment_obligation_paise"] / elig["avgDaily"] * 100 if is_match and elig["avgDaily"] else 0
        values["borrowing_check_flag"] = int(share > BORROWING_FLAG_PCT)
        if existing:
            status = existing["status"] if existing["status"] in ("viewing", "handed_off") and is_match else \
                ("matching" if is_match else "not_matched")
            update(conn, "loan_offers", {"id": existing["id"]}, {**values, "status": status})
            row = {**existing, **values, "status": status}
        else:
            row = insert(conn, "loan_offers", {"shop_id": shop_id, "lender_id": l["id"], **values,
                                               "status": "matching" if is_match else "not_matched", "created_at": now})
        rows.append({**row, "lender_name": l["name"], "sharePct": round(share)})
    return rows


def khata_recovery_pct(conn: Connection, shop_id: str, today: date) -> int | None:
    since = (today - timedelta(days=90)).isoformat()
    lent = scalar(conn, "SELECT COALESCE(SUM(amount_paise),0) FROM khata_entries WHERE shop_id = :s "
                        "AND created_at >= :since AND created_at < :cut", s=shop_id, since=since,
                  cut=(today - timedelta(days=7)).isoformat())
    back = scalar(conn, """SELECT COALESCE(SUM(p.amount_paise),0) FROM khata_payments p
                           JOIN khata_entries k ON k.id = p.khata_entry_id
                           WHERE k.shop_id = :s AND k.created_at >= :since AND k.created_at < :cut""",
                  s=shop_id, since=since, cut=(today - timedelta(days=7)).isoformat())
    return round(back / lent * 100) if lent else None


def digital_share_pct(conn: Connection, shop_id: str, today: date, days: int = 30) -> int | None:
    r = one(conn, """SELECT SUM(CASE WHEN payment_mode = 'paytm_upi' THEN amount_paise ELSE 0 END) AS paytm,
                            SUM(amount_paise) AS total FROM bills
                     WHERE shop_id = :s AND created_at >= :a AND created_at < :b""",
            s=shop_id, a=(today - timedelta(days=days)).isoformat(), b=today.isoformat())
    return round(r["paytm"] / r["total"] * 100) if r and r["total"] else None


def bills_on_time_pct(conn: Connection, shop_id: str, today: date) -> int | None:
    r = one(conn, """SELECT COUNT(*) AS n, SUM(CASE WHEN paid_at IS NOT NULL AND substr(paid_at,1,10) <= due_date
                                                THEN 1 ELSE 0 END) AS on_time
                     FROM purchase_bills WHERE shop_id = :s AND status = 'confirmed' AND due_date < :t""",
            s=shop_id, t=today.isoformat())
    return round(r["on_time"] / r["n"] * 100) if r and r["n"] else None


# ====================================================================== cash flow & P&L

def cash_flow(conn: Connection, shop_id: str, today: date) -> list[dict]:
    """Next 7 days: expected sales (same weekday, last 4 weeks) minus known dues and usual daily
    cash purchases. 'net' is the running position from today; a day below zero is tight."""
    hist = sales_by_day(conn, shop_id, today - timedelta(days=35), today - timedelta(days=1))
    daily_cash_buys = scalar(conn, """SELECT COALESCE(SUM(b.total_paise),0) FROM purchase_bills b
                                      JOIN distributors x ON x.id = b.distributor_id
                                      WHERE b.shop_id = :s AND x.credit_days = 0 AND b.status = 'confirmed'
                                        AND b.bill_date >= :a AND b.bill_date < :t""",
                             s=shop_id, a=(today - timedelta(days=28)).isoformat(), t=today.isoformat()) / 28
    running, out = 0.0, []
    for i in range(1, 8):
        day = today + timedelta(days=i)
        expected = same_weekday_avg(hist, day)
        rent = scalar(conn, "SELECT COALESCE(SUM(amount_paise),0) FROM expenses WHERE shop_id = :s "
                            "AND due_date = :d AND paid_at IS NULL", s=shop_id, d=day.isoformat())
        dist = scalar(conn, "SELECT COALESCE(SUM(total_paise),0) FROM purchase_bills WHERE shop_id = :s "
                            "AND status = 'confirmed' AND payment_status = 'unpaid' AND due_date = :d",
                      s=shop_id, d=day.isoformat())
        known = rent + dist
        running += expected - known - daily_cash_buys
        out.append({"date": day, "expected": expected, "known": known, "net": running, "tight": running < 0,
                    "note": "rent" if rent else "distributor_bill" if dist else None, "rent": rent, "dist": dist})
    return out


def pnl(conn: Connection, shop_id: str, today: date, days: int = 30) -> dict:
    start, end = today - timedelta(days=days), today - timedelta(days=1)
    a, b = start.isoformat(), today.isoformat()
    revenue = scalar(conn, "SELECT COALESCE(SUM(amount_paise),0) FROM bills WHERE shop_id = :s "
                           "AND created_at >= :a AND created_at < :b", s=shop_id, a=a, b=b)
    # Cost of goods = units sold x the cost recorded on each sale's stock movement (idx_stock_movements_ref).
    cogs_rows = all_(conn, """SELECT s.category, SUM(i.line_total_paise) AS rev,
                                     SUM(i.qty * m.cost_at_movement_paise) AS cogs
                              FROM bills bl JOIN bill_items i ON i.bill_id = bl.id
                              JOIN stock_items s ON s.id = i.stock_item_id
                              JOIN stock_movements m ON m.ref_id = bl.id AND m.stock_item_id = i.stock_item_id
                                                     AND m.ref_type = 'sale'
                              WHERE bl.shop_id = :s AND bl.created_at >= :a AND bl.created_at < :b
                              GROUP BY s.category""", s=shop_id, a=a, b=b)
    cogs = sum(r["cogs"] for r in cogs_rows)
    expenses = scalar(conn, "SELECT COALESCE(SUM(amount_paise),0) FROM expenses WHERE shop_id = :s "
                            "AND due_date >= :a AND due_date < :b", s=shop_id, a=a, b=b)
    cash = one(conn, "SELECT amount_paise FROM cash_sales_entries WHERE shop_id = :s AND period_to >= :a "
                     "ORDER BY created_at DESC LIMIT 1", s=shop_id, a=a)
    groups: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for r in cogs_rows:
        g = groups[CATEGORY_GROUPS.get(r["category"], "Other")]
        g[0] += r["rev"]
        g[1] += r["cogs"]
    stock_value = scalar(conn, "SELECT COALESCE(SUM(qty_on_hand * unit_cost_paise),0) FROM stock_items "
                               "WHERE shop_id = :s AND qty_on_hand > 0", s=shop_id)
    return {"from": start, "to": end, "revenue": revenue + (cash["amount_paise"] if cash else 0),
            "costOut": cogs + expenses, "stockValue": stock_value, "cash": cash["amount_paise"] if cash else None,
            "categories": sorted(({"category": k, "revenue": v[0],
                                   "marginPct": round((v[0] - v[1]) / v[0] * 100) if v[0] else 0}
                                  for k, v in groups.items()), key=lambda c: -c["revenue"])}


# ====================================================================== festival reorder draft

def plural(unit: str, n: int) -> str:
    if n == 1:
        return unit
    return unit + ("es" if unit.endswith(("x", "s", "ch")) else "s")


def units_sold(conn: Connection, item_id: str, start: date, end: date) -> int:
    return -scalar(conn, """SELECT COALESCE(SUM(qty),0) FROM stock_movements WHERE stock_item_id = :i
                            AND ref_type = 'sale' AND created_at >= :a AND created_at < :b""",
                   i=item_id, a=start.isoformat(), b=end.isoformat())


def ensure_festival_draft(conn: Connection, shop: dict, today: date) -> str | None:
    """Draft the festival order for the shop's main credit distributor, once per festival.
    Demand = recent daily sales x days to the festival x how much this item rose in the same
    run-up last year. Nothing is sent until the merchant taps Send."""
    fest = next_festival(today)
    if not fest:
        return None
    name, fest_day = fest
    existing = one(conn, "SELECT batch_id FROM reorder_drafts WHERE shop_id = :s AND festival = :f "
                         "ORDER BY created_at DESC LIMIT 1", s=shop["shop_id"], f=name)
    if existing:
        return existing["batch_id"]
    dist = one(conn, "SELECT * FROM distributors WHERE shop_id = :s ORDER BY credit_days DESC LIMIT 1",
               s=shop["shop_id"])
    if not dist:
        return None
    days_left = (fest_day - today).days
    last = last_festival(today)
    arriving = pending_bill_qty(conn, shop["shop_id"])
    lines = []
    for s in all_(conn, "SELECT * FROM stock_items WHERE shop_id = :s AND distributor_id = :x",
                  s=shop["shop_id"], x=dist["id"]):
        recent = units_sold(conn, s["id"], today - timedelta(days=14), today) / 14
        factor = 1.0
        if last:
            ahead = units_sold(conn, s["id"], last - timedelta(days=days_left), last) / max(1, days_left)
            before = units_sold(conn, s["id"], last - timedelta(days=days_left + 14), last - timedelta(days=days_left)) / 14
            factor = ahead / before if before else 1.0
        if factor < 1.3:
            continue  # not a festival item
        # Regular deliveries cover normal demand; this order covers only the festival uplift.
        need = recent * days_left * (factor - 1) - arriving.get(s["id"], 0)
        if need <= 0:
            continue
        packs = math.ceil(need / s["pack_size"])
        lines.append((packs * s["pack_size"] * s["unit_cost_paise"], s, packs))
    if not lines:
        return None
    batch = new_id()
    for _, s, packs in sorted(lines, key=lambda x: -x[0])[:6]:
        insert(conn, "reorder_drafts", {
            "batch_id": batch, "festival": name, "shop_id": shop["shop_id"], "stock_item_id": s["id"],
            "distributor_id": dist["id"], "distributor_vpa": dist["paytm_vpa"], "reason": "festival",
            "suggested_qty": packs * s["pack_size"], "suggested_discount_pct": None, "status": "pending",
            "approved_by": None, "sent_at": None, "created_at": clock.ts()})
    return batch
