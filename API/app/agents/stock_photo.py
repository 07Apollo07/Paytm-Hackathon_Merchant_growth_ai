"""Stock Photo Reader (stock-in from a photo of the products): the model looks at the goods and picks
items from the shop's own stock list with a count. Rules then drop anything not in the list, price
each line at the item's last purchase rate, mark low-confidence lines unclear, and save a pending
purchase bill. Stock moves only when the merchant confirms it on the bill-review screen.

Fallback (AI off/error/nothing recognised): no bill; the route answers 503 and the app offers the
distributor-receipt path instead.
"""

from __future__ import annotations

import json

from pydantic import BaseModel, Field

from .. import clock
from ..db import all_, insert, tx
from ..saakh.core import shop_of
from .runtime import Run, extract

AGENT = "stock_photo_reader"
MIN_CONFIDENCE = 0.7
MAX_QTY = 500


class PhotoLine(BaseModel):
    stockItemId: str = Field(description="id from the shop's stock list; never invent one")
    qty: int = Field(description="How many units you can count in the photo")
    confidence: float = Field(description="0..1: how sure you are about the item and the count")


class StockPhotoRead(BaseModel):
    lines: list[PhotoLine]


SYSTEM = """You look at a photo of goods that just arrived at a small Indian shop (kirana). Match each
product you can see to the shop's stock list and count the units. Use only ids from the list; skip
anything you can't match. Count what you see; if a case or outer box hides the count, give your best
count with a low confidence. Never guess prices."""


async def read(merchant_id: str, image_b64: str, mime: str) -> tuple[Run, dict | None]:
    """Returns (run, {"billId", "lines", "unclear"}) or (run, None) when there's nothing to review."""
    with tx() as c:
        shop = shop_of(c, merchant_id)
        items = {r["id"]: r for r in all_(c, "SELECT id, name, unit, unit_cost_paise FROM stock_items "
                                             "WHERE shop_id = :s ORDER BY name", s=shop["shop_id"])}
    stock_list = [{"id": i, "name": r["name"], "unit": r["unit"]} for i, r in items.items()]
    run = await extract(AGENT, StockPhotoRead, shop_id=shop["shop_id"], system=SYSTEM, tier="vision", content=[
        {"type": "text", "text": "Stock list: " + json.dumps(stock_list, ensure_ascii=False)},
        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{image_b64}"}}])
    if run.data is None:
        return run, None
    lines = [ln for ln in run.data.lines if ln.stockItemId in items and 1 <= ln.qty <= MAX_QTY]
    if not lines:
        return run, None

    now = clock.ts()
    rows = []
    for ln in lines:
        rate = items[ln.stockItemId]["unit_cost_paise"] or 0
        unclear = ln.confidence < MIN_CONFIDENCE
        rows.append({"stock_item_id": ln.stockItemId, "raw_name": items[ln.stockItemId]["name"], "qty": ln.qty,
                     "free_qty": 0, "rate_paise": rate, "line_total_paise": ln.qty * rate, "scheme_text": None,
                     "unclear": int(unclear), "unclear_reason": "Please check the quantity" if unclear else None})
    with tx() as c:
        pb = insert(c, "purchase_bills", {
            "shop_id": shop["shop_id"], "distributor_id": None, "bill_no": None,
            "bill_date": clock.today().isoformat(), "total_paise": sum(r["line_total_paise"] for r in rows),
            "due_date": None, "payment_status": "unpaid", "paid_at": None, "status": "pending_review",
            "bill_photo_url": None, "price_rise_flag": 0, "missed_scheme_flag": 0, "reviewed_at": None,
            "extracted_items": json.dumps({"source": "product_photo",
                                           "lines": [ln.model_dump() for ln in run.data.lines]}),
            "created_at": now})
        for r in rows:
            insert(c, "purchase_bill_items", {"purchase_bill_id": pb["id"], **r})
    return run, {"billId": pb["id"], "lines": len(rows), "unclear": sum(r["unclear"] for r in rows)}
