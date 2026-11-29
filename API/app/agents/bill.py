"""Bill Reader (Phase 1, bill photo → stock): reads a distributor bill photo into lines, then rules
take over — match each line to a stock item, compute line totals and the bill total in code, mark
anything low-confidence or unmatched as unclear, and save it as `pending_review`.

Nothing touches stock until the merchant confirms on the bill review screen; that review is the
check on what the model read. Price-rise and missed-scheme flags are computed by the existing review
view (routes._bill_view), not by the model.
Fallback: the seeded pending bill (a cached fixture), so the demo's bill review always opens.
"""

from __future__ import annotations

import json
import re

from pydantic import BaseModel, Field

from .. import clock
from ..db import all_, insert, one, tx
from ..saakh.core import shop_of
from .runtime import Run, extract

AGENT = "bill_reader"
MIN_CONFIDENCE = 0.7


class BillLineRead(BaseModel):
    name: str = Field(description="Item name exactly as printed")
    qty: int = Field(description="Billed quantity (units, not cases), as printed")
    freeQty: int = Field(0, description="Free units printed on the bill, 0 if none")
    rate: float = Field(description="Rate per unit in rupees, as printed")
    scheme: str | None = Field(None, description='Scheme as printed, e.g. "12+1"; null if none')
    confidence: float = Field(description="0..1: how sure you are about qty and rate on this line")


class BillRead(BaseModel):
    distributor: str | None = Field(description="Seller / distributor name at the top of the bill")
    billNo: str | None
    billDate: str | None = Field(description="YYYY-MM-DD if printed")
    lines: list[BillLineRead]


SYSTEM = """You read Indian kirana distributor bills (printed or handwritten; Marathi, Hindi or English).
Copy what is printed. Do not compute totals, do not fix numbers, do not guess missing ones: if a quantity
or rate is unreadable, give your best reading and a low confidence. One entry per item line; skip
totals, tax summaries and signatures."""


def _tokens(s: str) -> set[str]:
    """Words and numbers ("5KG" → {"5", "kg"}): the pack size tells "Sugar, 5 kg" from "Sugar, 1 kg"."""
    return {w for w in re.findall(r"[a-z]+|\d+", s.lower()) if len(w) > 1 or w.isdigit()}


def _match(name: str, items: list[dict]) -> dict | None:
    want = _tokens(name)
    best, score = None, 0.0
    for it in items:
        have = _tokens(it["name"])
        if want and have:
            s = len(want & have) / len(want | have)
            if s > score:
                best, score = it, s
    return best if score >= 0.34 else None


def _price_rise(row: dict, cost: dict) -> bool:
    last = cost.get(row["stock_item_id"])
    return bool(row["stock_item_id"] and last and row["rate_paise"] > last)


def _missed_free(row: dict) -> bool:
    """Same rule as the bill review: a "12+1" scheme owes qty // 12 free units."""
    m = re.fullmatch(r"\s*(\d+)\s*\+\s*(\d+)\s*", row["scheme_text"] or "")
    return bool(m) and int(m[1]) > 0 and row["qty"] // int(m[1]) * int(m[2]) > row["free_qty"]


def _fallback_bill(shop_id: str) -> dict | None:
    with tx() as c:
        return one(c, """SELECT b.id, (SELECT COUNT(*) FROM purchase_bill_items i WHERE i.purchase_bill_id = b.id) AS n,
                                (SELECT COUNT(*) FROM purchase_bill_items i WHERE i.purchase_bill_id = b.id
                                 AND i.unclear = 1) AS u
                         FROM purchase_bills b WHERE b.shop_id = :s AND b.status = 'pending_review'
                         ORDER BY b.created_at DESC LIMIT 1""", s=shop_id)


async def read(merchant_id: str, image_b64: str, mime: str) -> tuple[Run, dict | None]:
    """Returns (run, {"billId", "lines", "unclear"}) or (run, None) when there is nothing to show."""
    with tx() as c:
        shop = shop_of(c, merchant_id)

    def check(b: BillRead) -> list[str]:
        if not b.lines:
            return ["no item lines read"]
        bad = [ln.name for ln in b.lines if ln.qty < 0 or ln.qty > 10000 or ln.rate <= 0 or ln.rate > 100000]
        return [f"impossible qty/rate on {', '.join(bad)}"] if bad else []

    run = await extract(AGENT, BillRead, shop_id=shop["shop_id"], system=SYSTEM, tier="vision", validate=check,
                        content=[{"type": "text", "text": "Read this bill."},
                                 {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{image_b64}"}}])
    if run.data is None:
        fb = _fallback_bill(shop["shop_id"])
        return run, ({"billId": fb["id"], "lines": fb["n"], "unclear": fb["u"]} if fb else None)

    bill: BillRead = run.data
    now = clock.ts()
    with tx() as c:
        items = all_(c, "SELECT id, name, unit_cost_paise FROM stock_items WHERE shop_id = :s", s=shop["shop_id"])
        dists = all_(c, "SELECT id, name FROM distributors WHERE shop_id = :s", s=shop["shop_id"])
        dist = _match(bill.distributor or "", dists) if bill.distributor else None
        cost = {i["id"]: i["unit_cost_paise"] for i in items}
        rows = []
        for ln in bill.lines:
            st = _match(ln.name, items)
            rate = round(ln.rate * 100)
            reason = ("Item not found in your stock" if not st else
                      "Please check quantity and rate" if ln.confidence < MIN_CONFIDENCE else None)
            rows.append({"stock_item_id": st["id"] if st else None, "raw_name": ln.name, "qty": ln.qty,
                         "free_qty": max(0, ln.freeQty), "rate_paise": rate, "line_total_paise": ln.qty * rate,
                         "scheme_text": ln.scheme, "unclear": int(reason is not None), "unclear_reason": reason})
        pb = insert(c, "purchase_bills", {
            "shop_id": shop["shop_id"], "distributor_id": dist["id"] if dist else None, "bill_no": bill.billNo,
            "bill_date": bill.billDate if bill.billDate and re.fullmatch(r"\d{4}-\d{2}-\d{2}", bill.billDate)
            else clock.today().isoformat(),
            "total_paise": sum(r["line_total_paise"] for r in rows), "due_date": None, "payment_status": "unpaid",
            "paid_at": None, "status": "pending_review", "bill_photo_url": None,
            "extracted_items": json.dumps(bill.model_dump(mode="json"), ensure_ascii=False),
            "price_rise_flag": int(any(_price_rise(r, cost) for r in rows)),
            "missed_scheme_flag": int(any(_missed_free(r) for r in rows)), "reviewed_at": None, "created_at": now})
        for r in rows:
            insert(c, "purchase_bill_items", {"purchase_bill_id": pb["id"], **r})
    return run, {"billId": pb["id"], "lines": len(rows), "unclear": sum(r["unclear"] for r in rows)}
