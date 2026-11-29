"""Shared helpers: merchant lookup, envelope, money, dates, Paytm daily totals, event processing."""

from __future__ import annotations

import json
from datetime import date, timedelta
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import Connection

from seeding.config import DIWALI_DATES

from .. import clock, paytm_client as paytm
from ..db import all_, insert, one, update

# The frontend's offline fixtures use these ids; accept them so the app works without config.
FRONTEND_FIXTURE_IDS = {
    "6f1c2a30-0001-4000-8000-000000000001": "Sunita Patil",
    "6f1c2a30-0001-4000-8000-000000000002": "Raju Sabziwala",
}
ALIASES = {"sunita": "Sunita Patil", "raju": "Raju Sabziwala", "demo": "Sunita Patil"}
SOURCE = "local_mock"  # all data is synthetic; the frontend shows the DemoChip


def env(data) -> dict:
    return {"data": data, "source": SOURCE}


def money(paise: int | float | None) -> str | None:
    return None if paise is None else f"{Decimal(round(paise)) / 100:.2f}"


def d(value: str) -> date:
    return date.fromisoformat(value[:10])


def js_weekday(day: date) -> int:
    """0 = Sunday … 6 = Saturday (the frontend's convention)."""
    return (day.weekday() + 1) % 7


def months_between(start: date, end: date) -> int:
    return (end.year - start.year) * 12 + end.month - start.month - (1 if end.day < start.day else 0)


def add_months(day: date, n: int) -> date:
    y, m = divmod(day.month - 1 + n, 12)
    return date(day.year + y, m + 1, min(day.day, 28))


def next_festival(today: date, within_days: int = 45) -> tuple[str, date] | None:
    for dw in sorted(DIWALI_DATES):
        if 0 <= (dw - today).days <= within_days:
            return "Diwali", dw
    return None


def last_festival(today: date) -> date | None:
    past = [dw for dw in DIWALI_DATES if dw < today - timedelta(days=60)]
    return max(past) if past else None


def shop_of(conn: Connection, merchant_id: str) -> dict:
    """Resolve a merchant id (real uuid, frontend fixture uuid, or alias) to its merchant + shop row."""
    name = FRONTEND_FIXTURE_IDS.get(merchant_id) or ALIASES.get(merchant_id.lower())
    where, param = ("m.name = :v", name) if name else ("m.id = :v", merchant_id)
    row = one(conn, f"""SELECT m.id AS merchant_id, m.name AS merchant_name, m.paytm_mid, m.paytm_since,
                               m.segment, m.language, s.id AS shop_id, s.name AS shop_name, s.category,
                               s.device_type, s.area, s.city
                        FROM merchants m JOIN shops s ON s.merchant_id = m.id WHERE {where}""", v=param)
    if not row:
        raise HTTPException(404, "merchant not found")
    return row


def shop_by_id(conn: Connection, shop_id: str) -> dict:
    row = one(conn, "SELECT m.id AS merchant_id FROM shops s JOIN merchants m ON m.id = s.merchant_id "
                    "WHERE s.id = :s", s=shop_id)
    return shop_of(conn, row["merchant_id"])


def device_state(conn: Connection, shop_id: str) -> str:
    dev = one(conn, "SELECT status FROM device_health WHERE shop_id = :s ORDER BY device_type = 'qr'", s=shop_id)
    return {"ok": "working", "attention": "needs_attention", "silent": "offline"}.get((dev or {}).get("status"),
                                                                                      "working")


def shop_header(conn: Connection, shop: dict) -> dict:
    first = shop["merchant_name"].split()[0]
    return {"merchantId": shop["merchant_id"], "shopId": shop["shop_id"], "merchantName": shop["merchant_name"],
            "displayName": f"{first} ji", "shopName": shop["shop_name"], "area": shop["area"], "city": shop["city"],
            "device": {"state": device_state(conn, shop["shop_id"])}}


def event(conn: Connection, shop_id: str, source: str, type_: str, payload: dict, processed: bool = True):
    insert(conn, "events", {"shop_id": shop_id, "source": source, "type": type_, "payload": json.dumps(payload),
                            "occurred_at": clock.ts(), "processed_at": clock.ts() if processed else None})


# ------------------------------------------------------------------ Paytm daily totals (via the Paytm API)

async def paytm_daily(mid: str, start: date, end: date) -> dict[date, tuple[int, int]]:
    """Paytm collections per transaction day, from Paytm's settlements (T+1). {txn_date: (paise, count)}."""
    out: dict[date, tuple[int, int]] = {}
    s_from, s_to = start + timedelta(days=1), end + timedelta(days=1)  # settled the next day
    cur = s_from
    while cur <= s_to:
        chunk_end = min(cur + timedelta(days=30), s_to)
        page = 1
        while True:
            body = await paytm.settlement_list(mid, cur.isoformat(), chunk_end.isoformat(), page, 200)
            for r in body.get("settlementList", []):
                txn_day = d(r["settledDate"]) - timedelta(days=1)
                out[txn_day] = (int(Decimal(r["settledAmount"]) * 100), int(r["txnCount"]))
            if page * 200 >= int(body.get("totalCount") or 0):
                break
            page += 1
        cur = chunk_end + timedelta(days=1)
    return out


# ------------------------------------------------------------------ Paytm webhook events -> our books

def process_payment_events(conn: Connection):
    """A paid Paytm link that belongs to a khata entry records the repayment and closes the entry."""
    for ev in all_(conn, "SELECT * FROM events WHERE source = 'webhook' AND type = 'payment_success' "
                         "AND processed_at IS NULL ORDER BY occurred_at"):
        p = json.loads(ev["payload"] or "{}")
        link_id = p.get("linkId")
        if link_id:
            entry = one(conn, "SELECT * FROM khata_entries WHERE paytm_link_url LIKE :u AND status <> 'paid'",
                        u=f"%/{link_id}")
            if entry:
                paid = (all_(conn, "SELECT COALESCE(SUM(amount_paise),0) AS s FROM khata_payments "
                                   "WHERE khata_entry_id = :e", e=entry["id"])[0]["s"]) + p["amount_paise"]
                insert(conn, "khata_payments", {"khata_entry_id": entry["id"], "mode": "paytm_link",
                                                "paytm_txn_id": p.get("txnId"), "paytm_link_id": str(link_id),
                                                "amount_paise": p["amount_paise"], "paid_at": ev["occurred_at"]})
                update(conn, "khata_entries", {"id": entry["id"]},
                       {"status": "paid" if paid >= entry["amount_paise"] else "partially_paid"})
        update(conn, "events", {"id": ev["id"]}, {"processed_at": clock.ts()})
